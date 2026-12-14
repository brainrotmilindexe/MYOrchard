"""File ingestion: validation, parsing, type inference and relationship discovery."""

from __future__ import annotations

import io
import json
import re
from pathlib import Path
from typing import Any

import pandas as pd

from ..core.config import settings
from .profiling import profile_frame

_ID_HINT = re.compile(r"(_id$|^id$|^id_|code$|_key$)", re.I)


class IngestionError(ValueError):
    """Raised for user-facing ingestion problems (bad file, too large, empty)."""


def validate_filename(filename: str) -> str:
    safe = Path(filename).name  # strips any directory components (path traversal)
    ext = Path(safe).suffix.lower()
    if ext not in settings.allowed_extensions:
        raise IngestionError(
            f"Unsupported file type '{ext}'. Allowed: {', '.join(settings.allowed_extensions)}."
        )
    return safe


def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    seen: dict[str, int] = {}
    new_cols: list[str] = []
    for idx, col in enumerate(df.columns):
        name = str(col).strip()
        if not name or name.lower().startswith("unnamed:"):
            name = f"column_{idx + 1}"
        name = re.sub(r"\s+", "_", name)
        if name in seen:
            seen[name] += 1
            name = f"{name}_{seen[name]}"
        else:
            seen[name] = 0
        new_cols.append(name)
    out = df.copy()
    out.columns = new_cols
    # Drop columns that are completely empty and clearly parser artifacts.
    keep = [c for c in out.columns if not (out[c].isna().all() and c.startswith("column_"))]
    return out[keep]


def _read_csv(content: bytes) -> pd.DataFrame:
    attempts = [
        {"encoding": "utf-8", "sep": None, "engine": "python"},
        {"encoding": "utf-8-sig", "sep": None, "engine": "python"},
        {"encoding": "latin-1", "sep": None, "engine": "python"},
    ]
    last_error: Exception | None = None
    for kwargs in attempts:
        try:
            return pd.read_csv(
                io.BytesIO(content),
                nrows=settings.max_rows_per_table + 1,
                **kwargs,
            )
        except Exception as exc:  # noqa: BLE001 - try next encoding/separator
            last_error = exc
    raise IngestionError(f"Could not parse CSV file: {last_error}")


def _read_json(content: bytes) -> pd.DataFrame:
    """Accept an array of objects, a single object, or an object of columns."""
    try:
        payload = json.loads(content.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise IngestionError(f"Could not parse JSON file: {exc}") from exc

    records: Any = None
    if isinstance(payload, list):
        records = payload
    elif isinstance(payload, dict):
        values = list(payload.values())
        lists = [v for v in values if isinstance(v, list)]
        if payload and all(isinstance(v, list) for v in values):
            lengths = {len(v) for v in values}
            if len(lengths) != 1:
                raise IngestionError(
                    "JSON columns have different lengths, so no rectangular table can be built."
                )
            return pd.DataFrame(payload)
        if len(lists) == 1:
            records = lists[0]
        elif values and all(not isinstance(v, (list, dict)) for v in values):
            records = [payload]

    if not isinstance(records, list) or not records:
        raise IngestionError(
            "JSON must be an array of objects, a single object, or an object whose values are "
            "equal-length arrays. Nested structures are not flattened automatically."
        )
    if any(not isinstance(record, dict) for record in records):
        raise IngestionError("Every JSON record must be an object of field/value pairs.")
    return pd.DataFrame(records)


def _read_parquet(content: bytes) -> pd.DataFrame:
    if not content.startswith(b"PAR1") or not content.endswith(b"PAR1"):
        raise IngestionError("This file is not a valid Parquet file.")
    try:
        return pd.read_parquet(io.BytesIO(content))
    except Exception as exc:  # noqa: BLE001 - surface a readable message
        raise IngestionError(f"Could not read the Parquet file: {exc}") from exc


def read_upload(filename: str, content: bytes) -> list[tuple[str, pd.DataFrame, str | None]]:
    """Parse an uploaded file into ``[(table_name, dataframe, sheet_name)]``."""
    safe = validate_filename(filename)
    ext = Path(safe).suffix.lower()
    stem = re.sub(r"[^A-Za-z0-9]+", "_", Path(safe).stem).strip("_").lower() or "table"

    if ext not in {".parquet"} and b"\x00" in content[:65536]:
        raise IngestionError(
            "This file contains binary data and is not a readable text or Excel table. "
            "Export it as CSV, JSON, XLSX or Parquet before uploading."
        )

    if ext == ".csv":
        df = _read_csv(content)
        if df.shape[1] < 1:
            raise IngestionError("The CSV file contains no columns.")
        return [(stem, df, None)]

    if ext == ".json":
        df = _read_json(content)
        if df.shape[1] < 1:
            raise IngestionError("The JSON file contains no fields.")
        return [(stem, df, None)]

    if ext == ".parquet":
        df = _read_parquet(content)
        if df.shape[1] < 1:
            raise IngestionError("The Parquet file contains no columns.")
        return [(stem, df, None)]

    engine = "xlrd" if ext == ".xls" else "openpyxl"
    try:
        sheets = pd.read_excel(io.BytesIO(content), sheet_name=None, engine=engine)
    except Exception as exc:  # noqa: BLE001
        raise IngestionError(f"Could not read Excel file: {exc}") from exc

    parsed: list[tuple[str, pd.DataFrame, str | None]] = []
    for sheet_name, df in sheets.items():
        if df.empty or df.shape[1] == 0:
            continue
        suffix = re.sub(r"[^A-Za-z0-9]+", "_", str(sheet_name)).strip("_").lower()
        name = stem if len(sheets) == 1 else f"{stem}_{suffix}"
        parsed.append((name, df, str(sheet_name)))
    if not parsed:
        raise IngestionError("The workbook contains no non-empty sheets.")
    return parsed


def prepare_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Baseline normalization applied to every ingested table."""
    if df.shape[0] > settings.max_rows_per_table:
        raise IngestionError(
            f"Table exceeds the {settings.max_rows_per_table:,}-row limit. "
            "Split the file or raise MYORCHARD_MAX_ROWS."
        )
    if df.shape[1] > settings.max_columns_per_table:
        raise IngestionError(
            f"Table has {df.shape[1]} columns, above the {settings.max_columns_per_table}-column limit."
        )
    out = _normalize_columns(df)
    out = out.dropna(axis=0, how="all").reset_index(drop=True)
    return out


def apply_inferred_types(df: pd.DataFrame, profile: dict[str, Any]) -> tuple[pd.DataFrame, list[str]]:
    """Coerce values according to inferred roles, recording every change.

    Only high-confidence conversions are applied; anything ambiguous is left
    untouched so that the user can map or convert it explicitly.
    """
    out = df.copy()
    notes: list[str] = []
    for col in profile["columns"]:
        name = col["name"]
        if name not in out.columns:
            continue
        series = out[name]
        if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
            continue
        non_null = series.dropna()
        if non_null.empty:
            continue
        as_str = non_null.astype(str)

        if col["role"] == "date":
            parsed = pd.to_datetime(series.astype("string"), errors="coerce", format="mixed")
            ok = parsed.notna().sum()
            if ok >= 0.8 * len(non_null):
                out[name] = parsed
                notes.append(f"Parsed '{name}' as datetime ({int(ok)} values).")
            continue

        if col["role"] in {"identifier", "text", "category", "crop", "customer", "segment", "grade", "boolean"}:
            # Trim surrounding whitespace only; never change case or content.
            if (as_str.str.strip() != as_str).any():
                out[name] = series.astype("string").str.strip()
                notes.append(f"Stripped whitespace in '{name}'.")
            continue

        numeric_like = as_str.str.replace(",", "", regex=False).str.fullmatch(r"-?\d+(\.\d+)?").mean()
        if col["role"] in {"measure", "money", "price", "quantity", "area", "yield", "cost", "margin"} and numeric_like >= 0.95:
            coerced = pd.to_numeric(
                series.astype("string").str.replace(",", "", regex=False), errors="coerce"
            )
            if coerced.notna().sum() >= 0.95 * len(non_null):
                out[name] = coerced
                notes.append(f"Converted '{name}' to numeric.")
    return out, notes


def infer_relationships(tables: dict[str, pd.DataFrame]) -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    """Detect probable foreign keys between tables.

    A relationship requires: a key-like column name, near-unique values in the
    parent, and a meaningful value overlap. Results are suggestions shown to the
    user for confirmation -- no join is ever performed implicitly.
    """
    found: list[dict[str, Any]] = []
    by_table: dict[str, list[dict[str, Any]]] = {name: [] for name in tables}
    keys: dict[tuple[str, str], set[str]] = {}

    for tname, df in tables.items():
        for col in df.columns:
            if len(df) == 0:
                continue
            values = df[col].dropna().astype(str)
            if values.empty:
                continue
            distinct = values.nunique()
            if _ID_HINT.search(str(col)) or distinct <= max(30, len(df) * 0.05):
                keys[(tname, str(col))] = set(values.head(50_000).unique())

    for (p_table, p_col), p_vals in keys.items():
        p_df = tables[p_table]
        p_distinct = p_df[p_col].dropna().astype(str).nunique()
        if p_distinct == 0:
            continue
        p_unique_ratio = p_distinct / max(1, p_df[p_col].notna().sum())
        if p_unique_ratio < 0.9:
            continue
        for (c_table, c_col), c_vals in keys.items():
            if c_table == p_table:
                continue
            if not _ID_HINT.search(str(c_col)) and _ID_HINT.search(str(p_col)) is None:
                continue
            overlap = len(c_vals & p_vals) / max(1, len(c_vals))
            if overlap < 0.3:
                continue
            name_match = str(p_col).lower().replace("id", "").strip("_") == str(c_col).lower().replace("id", "").strip("_")
            confidence = round(min(1.0, 0.4 + 0.4 * overlap + (0.15 if name_match else 0.0)), 2)
            rel = {
                "parent_table": p_table,
                "parent_column": str(p_col),
                "child_table": c_table,
                "child_column": str(c_col),
                "overlap_pct": round(overlap * 100, 2),
                "orphan_pct": round((1 - overlap) * 100, 2),
                "parent_unique_ratio": round(p_unique_ratio, 3),
                "confidence": confidence,
                "name_match": name_match,
                "note": "Suggested relationship; confirm before relying on a join.",
            }
            found.append(rel)
            by_table[c_table].append(rel)

    # Keep the strongest relationship per child column.
    deduped: list[dict[str, Any]] = []
    best: dict[tuple[str, str], dict[str, Any]] = {}
    for rel in found:
        key = (rel["child_table"], rel["child_column"])
        if key not in best or rel["confidence"] > best[key]["confidence"]:
            best[key] = rel
    deduped = sorted(best.values(), key=lambda r: -r["confidence"])
    for name in by_table:
        by_table[name] = [r for r in deduped if r["child_table"] == name]
    return deduped, by_table


def build_profile(df: pd.DataFrame, table_name: str) -> dict[str, Any]:
    return profile_frame(df, table_name)
