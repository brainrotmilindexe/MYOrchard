"""Model training, listing, prediction and deletion endpoints."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..core.models import ModelRun
from ..core.security import require_workspace
from ..schemas import PredictRequest, TrainRequest
from ..services import datasets as ds_service, ml
from ..services.utils import to_native

router = APIRouter(prefix="/api/datasets", tags=["models"])


def _run_or_404(session: Session, dataset_id: str, run_id: str) -> ModelRun:
    run = session.get(ModelRun, run_id)
    if run is None or run.dataset_id != dataset_id:
        raise HTTPException(status_code=404, detail="Model run not found")
    return run


def _serialize(run: ModelRun) -> dict[str, Any]:
    return to_native(
        {
            "id": run.id,
            "table": run.table_name,
            "task": run.task,
            "target": run.target,
            "algorithm": run.algorithm,
            "features": run.features,
            "validation": run.validation,
            "metrics": run.metrics,
            "diagnostics": run.diagnostics,
            "notes": run.notes,
            "created_at": run.created_at.isoformat() if run.created_at else None,
        }
    )


@router.post("/{dataset_id}/models")
def train_model(
    dataset_id: str,
    payload: TrainRequest,
    session: Session = Depends(get_db),
    owner_id: str = Depends(require_workspace),
) -> dict[str, Any]:
    dataset = ds_service.get_dataset(session, owner_id, dataset_id)
    ds_service.apply_mappings(session, dataset)
    table = ds_service.get_table(dataset, payload.table_name)
    df = ds_service.load_clean(dataset, table.name)

    if payload.task in {"regression", "classification"} and not payload.target:
        raise HTTPException(status_code=400, detail="A target column is required for supervised learning")
    if payload.task == "forecast" and (not payload.target or not payload.time_column):
        raise HTTPException(status_code=400, detail="Forecasting needs both a time column and a value column")

    run = ModelRun(
        dataset_id=dataset.id,
        table_name=table.name,
        task=payload.task,
        target=payload.target,
        features=payload.features,
        algorithm=payload.algorithm or ml.DEFAULT_ALGO.get(payload.task, ""),
        validation="chronological" if payload.time_column else "holdout",
        metrics={},
        diagnostics={},
        notes="",
    )
    session.add(run)
    session.flush()

    try:
        if payload.task in {"regression", "classification"}:
            result = ml.train_supervised(
                df, table.name, payload.task, payload.target or "", payload.features,
                payload.algorithm or "", payload.time_column, payload.test_fraction,
            )
        elif payload.task == "clustering":
            result = ml.train_clustering(
                df, table.name, payload.features,
                payload.algorithm or "kmeans", payload.n_clusters,
            )
        elif payload.task == "anomaly":
            result = ml.detect_anomalies(df, table.name, payload.features)
        elif payload.task == "forecast":
            result = ml.forecast(
                df, table.name, payload.time_column or "", payload.target or "",
                "ME", "sum", payload.horizon, payload.algorithm or "auto",
            )
        else:
            raise HTTPException(status_code=400, detail=f"Unsupported task '{payload.task}'")
    except ml.ModelError as exc:
        session.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    model_object = result.pop("model_object", None)
    classes = result.pop("classes", None)
    artifact = ml.save_model(
        dataset.id,
        run.id,
        {
            "task": payload.task,
            "target": payload.target,
            "features": result.get("features", []),
            "model_object": model_object,
            "classes": classes,
            "algorithm": result.get("algorithm"),
        },
    )

    run.algorithm = result.get("algorithm", run.algorithm)
    run.features = result.get("features", [])
    run.metrics = result.get("metrics") or {}
    run.validation = result.get("validation", run.validation)
    run.diagnostics = {
        **(result.get("diagnostics") or {}),
        **{
            key: result[key]
            for key in (
                "feature_importance", "cross_validation", "confusion_matrix",
                "prediction_sample", "residual_plot", "comparison", "cluster_profiles",
                "cluster_sizes", "scatter", "anomalies", "anomaly_count", "anomaly_share",
                "forecast", "history", "partial_dependence", "leakage_checks",
                "limitations", "interpretation", "seasonal_period",
            )
            if key in result
        },
    }
    run.artifact_path = artifact
    run.notes = result.get("interpretation", "")
    session.commit()

    return to_native(
        {
            "run": _serialize(run),
            "result": {k: v for k, v in result.items()},
        }
    )


@router.get("/{dataset_id}/models")
def list_models(
    dataset_id: str,
    session: Session = Depends(get_db),
    owner_id: str = Depends(require_workspace),
) -> dict[str, Any]:
    ds_service.get_dataset(session, owner_id, dataset_id)
    runs = session.execute(
        select(ModelRun).where(ModelRun.dataset_id == dataset_id).order_by(ModelRun.created_at.desc())
    ).scalars().all()
    return to_native({"models": [_serialize(r) for r in runs]})


@router.get("/{dataset_id}/models/{run_id}")
def get_model(
    dataset_id: str, run_id: str,
    session: Session = Depends(get_db), owner_id: str = Depends(require_workspace),
) -> dict[str, Any]:
    ds_service.get_dataset(session, owner_id, dataset_id)
    return to_native({"model": _serialize(_run_or_404(session, dataset_id, run_id))})


@router.delete("/{dataset_id}/models/{run_id}")
def delete_model(
    dataset_id: str, run_id: str,
    session: Session = Depends(get_db), owner_id: str = Depends(require_workspace),
) -> dict[str, Any]:
    ds_service.get_dataset(session, owner_id, dataset_id)
    run = _run_or_404(session, dataset_id, run_id)
    if run.artifact_path and Path(run.artifact_path).exists():
        try:
            os.remove(run.artifact_path)
        except OSError:
            pass
    session.delete(run)
    session.commit()
    return {"status": "deleted", "id": run_id}


@router.post("/{dataset_id}/models/{run_id}/predict")
def predict(
    dataset_id: str,
    run_id: str,
    payload: PredictRequest,
    session: Session = Depends(get_db),
    owner_id: str = Depends(require_workspace),
) -> dict[str, Any]:
    ds_service.get_dataset(session, owner_id, dataset_id)
    run = _run_or_404(session, dataset_id, run_id)
    if not run.artifact_path or not Path(run.artifact_path).exists():
        raise HTTPException(status_code=410, detail="The saved model artifact is no longer available")
    if not payload.records:
        raise HTTPException(status_code=400, detail="Provide at least one record to score")
    if len(payload.records) > 500:
        raise HTTPException(status_code=400, detail="A maximum of 500 records can be scored per request")
    try:
        saved = ml.load_model(run.artifact_path)
        results = ml.predict(saved, payload.records)
    except ml.ModelError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"Could not score these records: {exc}") from exc
    return to_native({"run_id": run_id, "task": run.task, "predictions": results})
