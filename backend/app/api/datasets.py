"""Dataset, table, mapping, cleaning and export endpoints."""

from __future__ import annotations

import io
from typing import Any

import pandas as pd
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.config import settings
from ..core.db import get_db
from ..core.models import AnalysisRun, CleaningStep, Dataset, TableAsset
from ..core.security import require_workspace
from ..schemas import CleaningRequest, MappingUpdate, QueryParams, RenameDatasetRequest
from ..services import cleaning, datasets as ds_service, frames, ingestion
from ..services.profiling import profile_frame
from ..services.utils import to_native

router = APIRouter(prefix="/api/datasets", tags=["datasets"])


@router.get("")
def list_datasets(
    session: Session = Depends(get_db), owner_id: str = Depends(require_workspace)
) -> dict[str, Any]:
    rows = session.execute(
        select(Dataset).where(Dataset.owner_id == owner_id).order_by(Dataset.created_at.desc())
    ).scalars().all()
    return {"datasets": [ds_service.serialize_summary(d) for d in rows]}


@router.post("")
async def upload_dataset(
    files: list[UploadFile] = File(...),
    name: str = Form(""),
    description: str = Form(""),
    session: Session = Depends(get_db),
    owner_id: str = Depends(require_workspace),
) -> dict[str, Any]:
    if not files:
        raise HTTPException(status_code=400, detail="Upload at least one file")
    if len(files) > 10:
        raise HTTPException(status_code=400, detail="A maximum of 10 files can be uploaded at once")

    parsed: list[tuple[str, pd.DataFrame, str | None]] = []
    filenames: dict[str, str] = {}
    for upload in files:
        try:
            safe_name = ingestion.validate_filename(upload.filename or "upload.csv")
        except ingestion.IngestionError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        content = await upload.read()
        if len(content) > settings.max_upload_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"'{safe_name}' is larger than the {settings.max_upload_bytes // (1024 * 1024)} MB limit",
            )
        if not content:
            raise HTTPException(status_code=400, detail=f"'{safe_name}' is empty")
        try:
            tables = ingestion.read_upload(safe_name, content)
        except ingestion.IngestionError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        file_stem = ingestion.validate_filename(safe_name).rsplit(".", 1)[0]
        for table_name, df, sheet in tables:
            parsed.append((table_name, df, sheet))
            key = frames.slugify_table(table_name)
            filenames[key] = safe_name + (f" [{sheet}]" if sheet else "")
        del file_stem

    if not parsed:
        raise HTTPException(status_code=400, detail="No tables could be read from the upload")

    dataset_name = (name or "").strip() or (files[0].filename or "Uploaded dataset").rsplit(".", 1)[0]
    try:
        dataset = ds_service.create_dataset(
            session, owner_id, dataset_name, description, parsed, "upload", filenames
        )
    except ingestion.IngestionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    session.refresh(dataset)
    return ds_service.serialize_detail(session, dataset)


@router.post("/demo")
def install_demo(
    session: Session = Depends(get_db), owner_id: str = Depends(require_workspace)
) -> dict[str, Any]:
    dataset = ds_service.ensure_demo(session, owner_id)
    if dataset is None:
        raise HTTPException(status_code=500, detail="Demonstration data is unavailable on this installation")
    session.refresh(dataset)
    return ds_service.serialize_detail(session, dataset)


@router.get("/{dataset_id}")
def get_dataset(
    dataset_id: str, session: Session = Depends(get_db), owner_id: str = Depends(require_workspace)
) -> dict[str, Any]:
    dataset = ds_service.get_dataset(session, owner_id, dataset_id)
    ds_service.apply_mappings(session, dataset)
    session.refresh(dataset)
    return ds_service.serialize_detail(session, dataset)


@router.patch("/{dataset_id}")
def rename_dataset(
    dataset_id: str,
    payload: RenameDatasetRequest,
    session: Session = Depends(get_db),
    owner_id: str = Depends(require_workspace),
) -> dict[str, Any]:
    dataset = ds_service.get_dataset(session, owner_id, dataset_id)
    if payload.name:
        dataset.name = payload.name.strip()[:200]
    if payload.description is not None:
        dataset.description = payload.description[:2000]
    session.commit()
    return ds_service.serialize_detail(session, dataset)


@router.delete("/{dataset_id}")
def delete_dataset(
    dataset_id: str, session: Session = Depends(get_db), owner_id: str = Depends(require_workspace)
) -> dict[str, str]:
    dataset = ds_service.get_dataset(session, owner_id, dataset_id)
    ds_service.delete_dataset(session, dataset)
    return {"status": "deleted", "id": dataset_id}


@router.get("/{dataset_id}/tables/{table_name}/rows")
def table_rows(
    dataset_id: str,
    table_name: str,
    limit: int = Query(default=settings.default_page_size, ge=1, le=settings.max_page_size),
    offset: int = Query(default=0, ge=0),
    sort: str | None = None,
    order: str = Query(default="asc", pattern="^(asc|desc)$"),
    search: str | None = None,
    session: Session = Depends(get_db),
    owner_id: str = Depends(require_workspace),
) -> dict[str, Any]:
    dataset = ds_service.get_dataset(session, owner_id, dataset_id)
    ds_service.get_table(dataset, table_name)
    path = frames.parquet_path(dataset.id, table_name, "clean")
    return frames.paginate(path, limit, offset, sort, order, search)


@router.get("/{dataset_id}/tables/{table_name}/export")
def export_table(
    dataset_id: str,
    table_name: str,
    fmt: str = Query(default="csv", pattern="^(csv|xlsx)$"),
    session: Session = Depends(get_db),
    owner_id: str = Depends(require_workspace),
) -> Response:
    dataset = ds_service.get_dataset(session, owner_id, dataset_id)
    ds_service.get_table(dataset, table_name)
    df = frames.load_frame(dataset.id, table_name, "clean")
    if fmt == "csv":
        content = df.to_csv(index=False).encode("utf-8")
        media = "text/csv"
        filename = f"{dataset.id}-{table_name}-clean.csv"
    else:
        buffer = io.BytesIO()
        with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
            df.to_excel(writer, sheet_name=table_name[:31], index=False)
        content = buffer.getvalue()
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        filename = f"{dataset.id}-{table_name}-clean.xlsx"
    return Response(
        content=content,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{dataset_id}/quality")
def dataset_quality(
    dataset_id: str, session: Session = Depends(get_db), owner_id: str = Depends(require_workspace)
) -> dict[str, Any]:
    dataset = ds_service.get_dataset(session, owner_id, dataset_id)
    return to_native(
        {
            "dataset": dataset.name,
            "tables": [
                {
                    "table": t.name,
                    "rows": t.n_rows,
                    "columns": t.n_columns,
                    "quality": t.quality,
                }
                for t in dataset.tables
            ],
            "methodology": (
                "Score = 100 x (0.30 completeness + 0.20 validity + 0.15 uniqueness + "
                "0.15 consistency + 0.10 coverage + 0.10 integrity). Component inputs are returned with the score."
            ),
        }
    )


@router.put("/{dataset_id}/mappings")
def update_mappings(
    dataset_id: str,
    payload: MappingUpdate,
    session: Session = Depends(get_db),
    owner_id: str = Depends(require_workspace),
) -> dict[str, Any]:
    dataset = ds_service.get_dataset(session, owner_id, dataset_id)
    valid_roles = {
        "identifier", "date", "boolean", "measure", "money", "price", "quantity", "area",
        "yield", "cost", "margin", "grade", "crop", "customer", "segment", "category", "text", "number",
    }
    for mapping in payload.mappings:
        if mapping.role not in valid_roles:
            raise HTTPException(status_code=400, detail=f"Unknown role '{mapping.role}'")
        ds_service.set_mapping(session, dataset, mapping.table_name, mapping.column, mapping.role, mapping.unit)
    ds_service.apply_mappings(session, dataset)
    dataset = ds_service.get_dataset(session, owner_id, dataset_id)
    return ds_service.serialize_detail(session, dataset)


@router.post("/{dataset_id}/clean")
def clean_table(
    dataset_id: str,
    payload: CleaningRequest,
    session: Session = Depends(get_db),
    owner_id: str = Depends(require_workspace),
) -> dict[str, Any]:
    dataset = ds_service.get_dataset(session, owner_id, dataset_id)
    table = ds_service.get_table(dataset, payload.table_name)
    try:
        before = frames.load_frame(dataset.id, table.name, "clean")
        result_df, affected, summary = cleaning.apply_operation(
            dataset.id, table.name, payload.operation, payload.params, preview=payload.preview
        )
    except cleaning.CleaningError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    diff = cleaning.preview_diff(before, result_df, limit=8) if payload.preview else []

    if not payload.preview:
        last_seq = max(
            [s.sequence for s in session.execute(
                select(CleaningStep).where(
                    CleaningStep.dataset_id == dataset.id, CleaningStep.table_name == table.name
                )
            ).scalars().all()] or [0]
        )
        if payload.operation == "reset_table":
            before_rows = len(before)
            if before_rows:
                session.add(
                    CleaningStep(
                        dataset_id=dataset.id, table_name=table.name, sequence=last_seq + 1,
                        operation="reset_table", params={}, rows_affected=0,
                        summary=f"Reset to original upload ({affected:,} rows); {last_seq} prior step(s) retained in history.",
                    )
                )
                session.commit()
        else:
            session.add(
                CleaningStep(
                    dataset_id=dataset.id, table_name=table.name, sequence=last_seq + 1,
                    operation=payload.operation, params=payload.params,
                    rows_affected=affected, summary=summary,
                )
            )
            session.commit()
        relationships = table.relationships or []
        ds_service.refresh_table(session, dataset, table, relationships)
        session.refresh(table)

    return to_native(
        {
            "applied": not payload.preview,
            "operation": payload.operation,
            "rows_affected": affected,
            "summary": summary,
            "preview_rows": diff,
            "table": {
                "name": table.name,
                "rows": table.n_rows if not payload.preview else int(result_df.shape[0]),
                "columns": table.n_columns if not payload.preview else int(result_df.shape[1]),
                "quality": table.quality,
            },
            "profile": None if payload.preview else table.profile,
        }
    )


@router.get("/{dataset_id}/lineage")
def lineage(
    dataset_id: str,
    session: Session = Depends(get_db),
    owner_id: str = Depends(require_workspace),
) -> dict[str, Any]:
    dataset = ds_service.get_dataset(session, owner_id, dataset_id)
    steps = session.execute(
        select(CleaningStep)
        .where(CleaningStep.dataset_id == dataset.id)
        .order_by(CleaningStep.created_at, CleaningStep.sequence)
    ).scalars().all()
    return to_native(
        {
            "dataset": dataset.name,
            "steps": [
                {
                    "id": s.id,
                    "table": s.table_name,
                    "sequence": s.sequence,
                    "operation": s.operation,
                    "params": s.params,
                    "rows_affected": s.rows_affected,
                    "summary": s.summary,
                    "created_at": s.created_at.isoformat() if s.created_at else None,
                }
                for s in steps
            ],
        }
    )


@router.get("/{dataset_id}/tables/{table_name}/profile")
def table_profile(
    dataset_id: str,
    table_name: str,
    session: Session = Depends(get_db),
    owner_id: str = Depends(require_workspace),
) -> dict[str, Any]:
    dataset = ds_service.get_dataset(session, owner_id, dataset_id)
    ds_service.apply_mappings(session, dataset)
    table = ds_service.get_table(dataset, table_name)
    return to_native({"table": table.name, "profile": table.profile, "quality": table.quality})


@router.get("/{dataset_id}/suggestions")
def modelling_suggestions(
    dataset_id: str, session: Session = Depends(get_db), owner_id: str = Depends(require_workspace)
) -> dict[str, Any]:
    """Suggest candidate prediction targets based on variable roles."""
    dataset = ds_service.get_dataset(session, owner_id, dataset_id)
    suggestions = []
    for table in dataset.tables:
        profile = table.profile or {}
        columns = profile.get("columns", [])
        numeric = [c["name"] for c in columns if "numeric" in c and c.get("distinct", 0) > 3]
        cats = [c["name"] for c in columns if c["role"] in {"category", "grade", "boolean"} and 2 <= c.get("distinct", 0) <= 12]
        dates = [c["name"] for c in columns if c["role"] == "date"]
        role_targets = {
            "yield": "regression", "money": "regression", "margin": "regression",
            "quantity": "regression", "price": "regression", "cost": "regression",
        }
        for col in columns:
            role = col.get("role")
            if role in role_targets and col.get("distinct", 0) > 3:
                suggestions.append(
                    {
                        "table": table.name,
                        "target": col["name"],
                        "task": role_targets[role],
                        "reason": f"'{col['name']}' is a numeric {role} measure suitable for regression.",
                    }
                )
        for name in cats[:3]:
            suggestions.append(
                {
                    "table": table.name,
                    "target": name,
                    "task": "classification",
                    "reason": f"'{name}' has a small number of classes suitable for classification.",
                }
            )
        if dates and numeric:
            suggestions.append(
                {
                    "table": table.name,
                    "target": numeric[0],
                    "task": "forecast",
                    "time_column": dates[0],
                    "reason": f"'{numeric[0]}' can be forecast over '{dates[0]}'.",
                }
            )
        if numeric:
            suggestions.append(
                {
                    "table": table.name,
                    "target": None,
                    "task": "clustering",
                    "reason": f"Segment records using {len(numeric)} numeric variables.",
                }
            )
            suggestions.append(
                {
                    "table": table.name,
                    "target": None,
                    "task": "anomaly",
                    "reason": "Flag unusual records across the numeric variables.",
                }
            )
    return to_native({"suggestions": suggestions[:24]})
