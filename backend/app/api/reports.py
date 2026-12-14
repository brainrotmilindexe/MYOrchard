"""Report export endpoints (PDF, Excel, CSV)."""

from __future__ import annotations

import io
from datetime import datetime, timezone
from typing import Any

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..core.models import ModelRun, ReportArtifact
from ..core.security import require_workspace
from ..services import datasets as ds_service, frames, reports
from ..services.utils import fmt

router = APIRouter(prefix="/api/datasets", tags=["reports"])

KINDS = {"executive", "data_quality", "eda", "agriculture", "business", "insights", "model", "statistics"}


def _bundle(session: Session, dataset, model_run_id: str | None) -> dict[str, Any]:
    frames_by_table = {t.name: ds_service.load_clean(dataset, t.name) for t in dataset.tables}
    bundle: dict[str, Any] = {
        "dataset": dataset,
        "tables": dataset.tables,
        "frames": frames_by_table,
        "model_summary": None,
    }
    bundle["analysis"] = reports._analyse(bundle)
    run = None
    if model_run_id:
        run = session.get(ModelRun, model_run_id)
    else:
        run = session.execute(
            select(ModelRun).where(ModelRun.dataset_id == dataset.id).order_by(ModelRun.created_at.desc())
        ).scalars().first()
    if run and run.task in {"regression", "classification"}:
        metrics = run.metrics or {}
        bundle["model_summary"] = {
            "task": run.task,
            "algorithm": run.algorithm,
            "target": run.target,
            "validation": run.validation,
            "metrics": metrics,
            "notes": run.notes,
        }
    return bundle


def _csv(bundle: dict[str, Any], kind: str) -> bytes:
    analysis = bundle["analysis"]
    rows: list[dict[str, Any]] = []
    dataset = bundle["dataset"]
    rows.append({"section": "dataset", "metric": "name", "value": dataset.name})
    rows.append({"section": "dataset", "metric": "source", "value": dataset.source})
    rows.append({"section": "dataset", "metric": "tables", "value": len(analysis["tables"])})
    rows.append({"section": "dataset", "metric": "rows", "value": sum(e["table"].n_rows for e in analysis["tables"])})

    for entry in analysis["tables"]:
        q = entry["quality"] or {}
        rows.append({"section": "quality", "metric": f"{entry['name']} score", "value": q.get("score")})
        for component, value in (q.get("components") or {}).items():
            rows.append({"section": "quality", "metric": f"{entry['name']} {component}", "value": value})

    if analysis.get("business"):
        for kpi in analysis["business"]["kpis"]:
            rows.append({"section": "business", "metric": kpi["label"], "value": kpi.get("value"), "basis": kpi.get("basis")})
    if analysis.get("agri"):
        for kpi in analysis["agri"]["kpis"]:
            rows.append({"section": "agriculture", "metric": kpi["label"], "value": kpi.get("value"), "basis": kpi.get("basis")})
    for insight in analysis["insights"].get("insights", []):
        rows.append(
            {
                "section": "insight",
                "metric": insight["question"],
                "value": insight["interpretation"],
                "score": insight["score"],
            }
        )
    return pd.DataFrame(rows).to_csv(index=False).encode("utf-8")


@router.get("/{dataset_id}/reports/{kind}")
def generate_report(
    dataset_id: str,
    kind: str,
    fmt: str = Query(default="pdf", pattern="^(pdf|xlsx|csv|json|html)$"),
    model_run_id: str | None = None,
    session: Session = Depends(get_db),
    owner_id: str = Depends(require_workspace),
) -> Response:
    if kind not in KINDS:
        raise HTTPException(status_code=404, detail=f"Unknown report kind '{kind}'")
    dataset = ds_service.get_dataset(session, owner_id, dataset_id)
    if not dataset.tables:
        raise HTTPException(status_code=422, detail="This dataset has no tables to report on")
    bundle = _bundle(session, dataset, model_run_id)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    base = f"{kind}-{stamp}"
    if fmt == "json":
        return Response(
            content=__import__("json").dumps(
                {
                    "dataset": ds_service.serialize_summary(dataset),
                    "tables": [
                        {"name": e["name"], "quality": e["quality"], "rows": e["table"].n_rows}
                        for e in bundle["analysis"]["tables"]
                    ],
                    "business": bundle["analysis"].get("business"),
                    "agriculture": bundle["analysis"].get("agri"),
                    "insights": bundle["analysis"]["insights"],
                },
                default=str,
            ),
            media_type="application/json",
        )
    if fmt == "csv":
        content = _csv(bundle, kind)
        media = "text/csv"
        filename = f"{base}.csv"
    elif fmt == "xlsx":
        content = reports.build_excel(bundle, kind)
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        filename = f"{base}.xlsx"
    elif fmt == "html":
        content = reports.build_html(bundle, kind)
        media = "text/html; charset=utf-8"
        filename = f"{base}.html"
    else:
        content = reports.build_pdf(bundle, kind)
        media = "application/pdf"
        filename = f"{base}.pdf"

    path = reports.save_report(dataset.id, content, filename)
    session.add(
        ReportArtifact(dataset_id=dataset.id, kind=kind, fmt=fmt, filename=filename, path=path)
    )
    session.commit()
    return Response(
        content=content,
        media_type=media,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(content)),
        },
    )


@router.get("/{dataset_id}/reports")
def list_reports(
    dataset_id: str,
    session: Session = Depends(get_db),
    owner_id: str = Depends(require_workspace),
) -> dict[str, Any]:
    ds_service.get_dataset(session, owner_id, dataset_id)
    artifacts = session.execute(
        select(ReportArtifact)
        .where(ReportArtifact.dataset_id == dataset_id)
        .order_by(ReportArtifact.created_at.desc())
        .limit(50)
    ).scalars().all()
    return {
        "reports": [
            {
                "id": a.id,
                "kind": a.kind,
                "format": a.fmt,
                "filename": a.filename,
                "created_at": a.created_at.isoformat() if a.created_at else None,
                "size_bytes": len(open(a.path, "rb").read()) if a.path and __import__("os").path.exists(a.path) else None,
            }
            for a in artifacts
        ]
    }
