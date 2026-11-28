"""Dataset lifecycle: creation, metadata refresh, mapping overrides, deletion."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.config import BASE_DIR, settings
from ..core.models import CleaningStep, ColumnMapping, Dataset, TableAsset
from . import frames, ingestion
from .profiling import profile_frame
from .quality import score_table

DEMO_DIR = BASE_DIR / "data" / "sample" / "original"
DEMO_NAME = "Mango Orchard Demonstration (synthetic)"
DEMO_FILES = [
    ("seasons.csv", "seasons"),
    ("varieties.csv", "varieties"),
    ("orchard_blocks.csv", "orchard_blocks"),
    ("buyers.csv", "buyers"),
    ("harvest.csv", "harvest"),
    ("sales.csv", "sales"),
    ("expenses.csv", "expenses"),
]


def _iso(dt: datetime | None) -> str:
    return (dt or datetime.now(timezone.utc)).isoformat()


def get_dataset(session: Session, owner_id: str, dataset_id: str) -> Dataset:
    ds = session.get(Dataset, dataset_id)
    if ds is None or ds.owner_id != owner_id:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return ds


def get_table(dataset: Dataset, table_name: str) -> TableAsset:
    for table in dataset.tables:
        if table.name == table_name:
            return table
    raise HTTPException(status_code=404, detail=f"Table '{table_name}' not found")


def load_clean(dataset: Dataset, table_name: str) -> pd.DataFrame:
    get_table(dataset, table_name)
    return frames.load_frame(dataset.id, table_name, "clean")


def refresh_table(
    session: Session,
    dataset: Dataset,
    table: TableAsset,
    relationships: list[dict[str, Any]] | None = None,
    persist: bool = True,
) -> TableAsset:
    """Recompute row counts, profile and quality for a table's clean version."""
    df = frames.load_frame(dataset.id, table.name, "clean")
    if relationships is None:
        relationships = table.relationships or []
    profile = profile_frame(df, table.name)
    for col in profile["columns"]:
        col.setdefault("inferred_role", col["role"])
    table.profile = profile
    table.n_rows = int(df.shape[0])
    table.n_columns = int(df.shape[1])
    table.quality = score_table(profile, relationships)
    table.quality["rows"] = table.n_rows
    table.relationships = relationships
    table.columns = [
        {
            "name": c["name"],
            "dtype": c["dtype"],
            "role": c["role"],
            "unit": c.get("unit"),
            "missing_pct": c.get("missing_pct", 0),
        }
        for c in profile["columns"]
    ]
    if persist:
        dataset.updated_at = datetime.now(timezone.utc)
        session.add(table)
        session.add(dataset)
        session.commit()
    return table


def apply_mappings(session: Session, dataset: Dataset) -> None:
    """Merge user-confirmed mappings into each table's profile."""
    mappings = session.execute(
        select(ColumnMapping).where(ColumnMapping.dataset_id == dataset.id)
    ).scalars().all()
    by_table: dict[str, dict[str, ColumnMapping]] = {}
    for m in mappings:
        by_table.setdefault(m.table_name, {})[m.column] = m

    for table in dataset.tables:
        table_maps = by_table.get(table.name, {})
        profile = dict(table.profile or {})
        cols = []
        for col in profile.get("columns", []):
            col = dict(col)
            col.setdefault("inferred_role", col["role"])
            override = table_maps.get(col["name"])
            if override:
                col["role"] = override.role
                col["role_source"] = "user"
                if override.unit:
                    col["unit"] = override.unit
            else:
                col["role_source"] = "inferred"
            cols.append(col)
        profile["columns"] = cols
        profile["numeric_columns"] = [c["name"] for c in cols if "numeric" in c]
        profile["categorical_columns"] = [
            c["name"] for c in cols if c["role"] in {"category", "text", "crop", "customer", "segment", "grade", "boolean"}
        ]
        table.profile = profile
        table.columns = [
            {
                "name": c["name"],
                "dtype": c["dtype"],
                "role": c["role"],
                "unit": c.get("unit"),
                "missing_pct": c.get("missing_pct", 0),
            }
            for c in cols
        ]
        session.add(table)
    session.commit()


def set_mapping(
    session: Session, dataset: Dataset, table_name: str, column: str, role: str, unit: str | None
) -> None:
    table = get_table(dataset, table_name)
    valid = {c["name"] for c in (table.profile or {}).get("columns", [])}
    if column not in valid and valid:
        raise HTTPException(status_code=400, detail=f"Column '{column}' not in table '{table_name}'")
    mapping = session.execute(
        select(ColumnMapping).where(
            ColumnMapping.dataset_id == dataset.id,
            ColumnMapping.table_name == table_name,
            ColumnMapping.column == column,
        )
    ).scalar_one_or_none()
    if mapping is None:
        mapping = ColumnMapping(
            dataset_id=dataset.id, table_name=table_name, column=column, role=role, unit=unit
        )
    else:
        mapping.role = role
        mapping.unit = unit
    session.add(mapping)
    session.commit()


def serialize_summary(ds: Dataset) -> dict[str, Any]:
    qualities = [t.quality.get("score") for t in ds.tables if t.quality]
    return {
        "id": ds.id,
        "name": ds.name,
        "description": ds.description,
        "source": ds.source,
        "domain": ds.domain,
        "status": ds.status,
        "created_at": _iso(ds.created_at),
        "updated_at": _iso(ds.updated_at),
        "tables": len(ds.tables),
        "rows": sum(t.n_rows for t in ds.tables),
        "columns": sum(t.n_columns for t in ds.tables),
        "quality_score": round(sum(qualities) / len(qualities), 2) if qualities else None,
    }


def serialize_detail(session: Session, ds: Dataset) -> dict[str, Any]:
    base = serialize_summary(ds)
    steps = session.execute(
        select(CleaningStep)
        .where(CleaningStep.dataset_id == ds.id)
        .order_by(CleaningStep.created_at, CleaningStep.sequence)
    ).scalars().all()
    base["table_details"] = [
        {
            "name": t.name,
            "original_filename": t.original_filename,
            "sheet_name": t.sheet_name,
            "n_rows": t.n_rows,
            "n_columns": t.n_columns,
            "columns": t.columns,
            "quality": t.quality,
            "profile": t.profile,
            "relationships": t.relationships,
        }
        for t in ds.tables
    ]
    base["lineage"] = [
        {
            "id": s.id,
            "table_name": s.table_name,
            "sequence": s.sequence,
            "operation": s.operation,
            "params": s.params,
            "rows_affected": s.rows_affected,
            "summary": s.summary,
            "created_at": _iso(s.created_at),
        }
        for s in steps
    ]
    return base


def create_dataset(
    session: Session,
    owner_id: str,
    name: str,
    description: str,
    parsed: list[tuple[str, pd.DataFrame, str | None]],
    source: str = "upload",
    filenames: dict[str, str] | None = None,
) -> Dataset:
    """Persist parsed tables as Parquet and build all metadata."""
    ds = Dataset(
        owner_id=owner_id,
        name=name or "Untitled dataset",
        description=description or "",
        source=source,
        status="ready",
    )
    session.add(ds)
    session.flush()

    prepared: dict[str, pd.DataFrame] = {}
    for table_name, df, sheet in parsed:
        if not table_name:
            table_name = "table"
        base_name = frames.slugify_table(table_name)
        candidate, suffix = base_name, 2
        while candidate in prepared:
            candidate = f"{base_name}_{suffix}"
            suffix += 1
        prepared[candidate] = ingestion.prepare_frame(df)

    if not prepared:
        session.rollback()
        raise HTTPException(status_code=400, detail="No usable data found in the upload")

    relationships, by_table = ingestion.infer_relationships(prepared)

    for table_name, raw_df in prepared.items():
        frames.save_frame(ds.id, table_name, raw_df, "raw")
        profile = profile_frame(raw_df, table_name)
        typed_df, type_notes = ingestion.apply_inferred_types(raw_df, profile)
        frames.save_frame(ds.id, table_name, typed_df, "clean")

        asset = TableAsset(
            dataset_id=ds.id,
            name=table_name,
            original_filename=(filenames or {}).get(table_name, ""),
            sheet_name=next((s for n, _d, s in parsed if frames.slugify_table(n) == table_name), None),
            raw_path=str(frames.parquet_path(ds.id, table_name, "raw")),
            clean_path=str(frames.parquet_path(ds.id, table_name, "clean")),
            relationships=by_table.get(table_name, []),
        )
        session.add(asset)
        session.flush()
        if type_notes:
            session.add(
                CleaningStep(
                    dataset_id=ds.id,
                    table_name=table_name,
                    sequence=1,
                    operation="infer_types",
                    params={"automatic": True},
                    rows_affected=0,
                    summary="; ".join(type_notes),
                )
            )
        refresh_table(session, ds, asset, by_table.get(table_name, []), persist=False)

    domain = "agriculture" if _looks_agricultural(prepared) else "business"
    ds.domain = domain
    ds.updated_at = datetime.now(timezone.utc)
    session.add(ds)
    session.commit()
    session.refresh(ds)
    apply_mappings(session, ds)
    session.refresh(ds)
    return ds


def _looks_agricultural(tables: dict[str, pd.DataFrame]) -> bool:
    tokens = {"harvest", "yield", "crop", "variety", "orchard", "farm", "acre", "hectare", "plot", "tree"}
    names: set[str] = set()
    for tname, df in tables.items():
        names.add(tname.lower())
        names.update(str(c).lower() for c in df.columns)
    return len({n for n in names if any(tok in n for tok in tokens)}) >= 2


def ensure_demo(session: Session, owner_id: str) -> Dataset | None:
    """Install the preserved mango dataset into this workspace once."""
    if not DEMO_DIR.exists():
        return None
    existing = session.execute(
        select(Dataset).where(Dataset.owner_id == owner_id, Dataset.source == "demo")
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    parsed: list[tuple[str, pd.DataFrame, str | None]] = []
    filenames: dict[str, str] = {}
    for filename, table in DEMO_FILES:
        path = DEMO_DIR / filename
        if not path.exists():
            continue
        df = pd.read_csv(path)
        parsed.append((table, df, None))
        filenames[frames.slugify_table(table)] = filename
    if not parsed:
        return None
    return create_dataset(
        session,
        owner_id,
        DEMO_NAME,
        "The original MYOrchard mango dataset (7 tables, 15 synthetic seasons, 2011-12 to 2025-26). "
        "All values are synthetic and must not be read as real agricultural observations.",
        parsed,
        source="demo",
        filenames=filenames,
    )


def delete_dataset(session: Session, ds: Dataset) -> None:
    dataset_id = ds.id
    session.delete(ds)
    session.commit()
    frames.delete_dataset_files(dataset_id)
    report_dir = settings.reports_dir / dataset_id
    model_dir = settings.models_dir / dataset_id
    for path in (report_dir, model_dir):
        if path.exists():
            for child in Path(path).glob("*"):
                child.unlink(missing_ok=True)
            path.rmdir()
