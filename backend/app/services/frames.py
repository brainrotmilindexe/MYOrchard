"""Parquet-backed dataset storage and safe analytical querying."""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any, Literal

import duckdb
import pandas as pd

from ..core.config import settings

_VERSION = Literal["raw", "clean"]


def slugify_table(name: str) -> str:
    """Filesystem-safe table name; prevents path traversal."""
    slug = re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_").lower()
    return slug[:60] or "table"


def table_dir(dataset_id: str, table_name: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", dataset_id):
        raise ValueError("Invalid dataset id")
    path = settings.datasets_dir / dataset_id / slugify_table(table_name)
    path.mkdir(parents=True, exist_ok=True)
    return path


def parquet_path(dataset_id: str, table_name: str, version: str = "clean") -> Path:
    return table_dir(dataset_id, table_name) / f"{version}.parquet"


def save_frame(dataset_id: str, table_name: str, df: pd.DataFrame, version: str = "clean") -> Path:
    path = parquet_path(dataset_id, table_name, version)
    df.to_parquet(path, index=False, compression="snappy")
    return path


def load_frame(dataset_id: str, table_name: str, version: str = "clean") -> pd.DataFrame:
    path = parquet_path(dataset_id, table_name, version)
    if not path.exists():
        raise FileNotFoundError(f"Table '{table_name}' has no {version} data")
    return pd.read_parquet(path)


def copy_raw_to_clean(dataset_id: str, table_name: str) -> None:
    shutil.copyfile(
        parquet_path(dataset_id, table_name, "raw"),
        parquet_path(dataset_id, table_name, "clean"),
    )


def delete_dataset_files(dataset_id: str) -> None:
    if not re.fullmatch(r"[0-9a-f]{32}", dataset_id):
        return
    target = settings.datasets_dir / dataset_id
    if target.exists():
        shutil.rmtree(target, ignore_errors=True)


def _connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(database=":memory:")
    con.execute(f"SET memory_limit='{settings.duckdb_memory_limit}'")
    con.execute("SET threads=2")
    return con


def _source(path: Path) -> str:
    return "read_parquet('" + str(path).replace("'", "''") + "')"


def frame_schema(path: Path) -> list[dict[str, str]]:
    con = _connect()
    try:
        rows = con.execute(f"DESCRIBE SELECT * FROM {_source(path)}").fetchall()
        return [{"name": r[0], "type": r[1]} for r in rows]
    finally:
        con.close()


def row_count(path: Path) -> int:
    con = _connect()
    try:
        return int(con.execute(f"SELECT count(*) FROM {_source(path)}").fetchone()[0])
    finally:
        con.close()


def paginate(
    path: Path,
    limit: int = 50,
    offset: int = 0,
    sort: str | None = None,
    order: str = "asc",
    search: str | None = None,
) -> dict[str, Any]:
    """Paginated, optionally filtered read. Column identifiers are validated."""
    schema = frame_schema(path)
    colnames = [c["name"] for c in schema]
    text_cols = [c["name"] for c in schema if "CHAR" in c["type"].upper() or "VARCHAR" in c["type"].upper()]

    where = ""
    params: list[Any] = []
    if search:
        if text_cols:
            clauses = " OR ".join(
                f"CAST(\"{c}\" AS VARCHAR) ILIKE ?" for c in text_cols
            )
            where = f" WHERE ({clauses})"
            params.extend([f"%{search}%"] * len(text_cols))
        else:
            where = " WHERE CAST(t.* AS VARCHAR) ILIKE ?"  # pragma: no cover

    order_sql = ""
    if sort and sort in colnames:
        direction = "DESC" if str(order).lower() == "desc" else "ASC"
        order_sql = f' ORDER BY "{sort}" {direction} NULLS LAST'

    con = _connect()
    try:
        total = int(
            con.execute(f"SELECT count(*) FROM {_source(path)} AS t{where}", params).fetchone()[0]
        )
        df = con.execute(
            f"SELECT * FROM {_source(path)} AS t{where}{order_sql} LIMIT ? OFFSET ?",
            [*params, int(limit), int(offset)],
        ).fetch_df()
    finally:
        con.close()

    records = df.astype(object).where(pd.notna(df), None).to_dict(orient="records")
    for rec in records:
        for k, v in rec.items():
            if hasattr(v, "isoformat"):
                rec[k] = v.isoformat()
    return {"rows": records, "total": total, "limit": limit, "offset": offset, "columns": schema}
