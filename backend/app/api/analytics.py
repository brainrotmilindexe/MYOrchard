"""Exploratory, statistical, domain, discovery and simulation endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..core.models import AnalysisRun
from ..core.security import require_workspace
from ..schemas import RegressionRequest, SimulationRequest, StatsTestRequest
from ..services import agri, business, datasets as ds_service, eda, insights, ml, simulate, stats
from ..services.utils import to_native

router = APIRouter(prefix="/api/datasets", tags=["analytics"])


def _table(dataset, name: str):
    return ds_service.get_table(dataset, name)


def _load(session, owner_id, dataset_id, table_name):
    dataset = ds_service.get_dataset(session, owner_id, dataset_id)
    ds_service.apply_mappings(session, dataset)
    table = _table(dataset, table_name)
    df = ds_service.load_clean(dataset, table.name)
    return dataset, table, df


def _record(session, dataset, kind: str, params: dict, summary: dict) -> None:
    session.add(AnalysisRun(dataset_id=dataset.id, kind=kind, params=params, summary=summary))
    session.commit()


def _numeric_columns(table) -> list[str]:
    return [c["name"] for c in (table.profile or {}).get("columns", []) if "numeric" in c]


def _best_table(dataset, module: str):
    """Pick the table that best supports the requested domain module."""
    best, best_score = None, 0
    for table in dataset.tables:
        if not table.profile:
            continue
        df = ds_service.load_clean(dataset, table.name)
        if module in {"agriculture", "business", "insights"}:
            module_service = agri if module == "agriculture" else business
            try:
                result = module_service.analyze(df, table.profile, table.name)
            except Exception:  # noqa: BLE001
                continue
            if not result.get("available"):
                continue
            score = len(result.get("kpis", []))
            if module == "insights":
                score = table.n_rows
            if score > best_score:
                best, best_score = table, score
    return best


@router.get("/{dataset_id}/tables/{table_name}/eda/overview")
def eda_overview(
    dataset_id: str, table_name: str,
    session: Session = Depends(get_db), owner_id: str = Depends(require_workspace),
) -> dict[str, Any]:
    dataset, table, df = _load(session, owner_id, dataset_id, table_name)
    return to_native({"table": table.name, "overview": eda.overview(df, table.profile or {})})


@router.get("/{dataset_id}/tables/{table_name}/eda/univariate")
def eda_univariate(
    dataset_id: str, table_name: str, column: str,
    session: Session = Depends(get_db), owner_id: str = Depends(require_workspace),
) -> dict[str, Any]:
    dataset, table, df = _load(session, owner_id, dataset_id, table_name)
    if column not in df.columns:
        raise HTTPException(status_code=404, detail=f"Column '{column}' not found")
    try:
        return to_native({"table": table.name, "analysis": eda.univariate(df, column)})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{dataset_id}/tables/{table_name}/eda/correlation")
def eda_correlation(
    dataset_id: str, table_name: str,
    columns: str | None = Query(default=None, description="Comma-separated columns"),
    method: str = Query(default="pearson", pattern="^(pearson|spearman)$"),
    session: Session = Depends(get_db), owner_id: str = Depends(require_workspace),
) -> dict[str, Any]:
    dataset, table, df = _load(session, owner_id, dataset_id, table_name)
    requested = [c.strip() for c in columns.split(",")] if columns else _numeric_columns(table)
    requested = requested[:40]
    try:
        result = eda.correlation_matrix(df, requested, method)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return to_native({"table": table.name, "analysis": result})


@router.get("/{dataset_id}/tables/{table_name}/eda/bivariate")
def eda_bivariate(
    dataset_id: str, table_name: str, x: str, y: str,
    session: Session = Depends(get_db), owner_id: str = Depends(require_workspace),
) -> dict[str, Any]:
    dataset, table, df = _load(session, owner_id, dataset_id, table_name)
    try:
        return to_native({"table": table.name, "analysis": eda.bivariate_numeric(df, x, y)})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{dataset_id}/tables/{table_name}/eda/pca")
def eda_pca(
    dataset_id: str, table_name: str, columns: str | None = None,
    session: Session = Depends(get_db), owner_id: str = Depends(require_workspace),
) -> dict[str, Any]:
    dataset, table, df = _load(session, owner_id, dataset_id, table_name)
    requested = [c.strip() for c in columns.split(",")] if columns else _numeric_columns(table)
    try:
        return to_native({"table": table.name, "analysis": eda.pca_analysis(df, requested[:20])})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{dataset_id}/tables/{table_name}/eda/temporal")
def eda_temporal(
    dataset_id: str, table_name: str, date_column: str, measure: str,
    freq: str = Query(default="ME", pattern="^(D|W|ME|QE|YE)$"),
    agg: str = Query(default="sum", pattern="^(sum|mean)$"),
    ma_window: int = Query(default=3, ge=1, le=24),
    session: Session = Depends(get_db), owner_id: str = Depends(require_workspace),
) -> dict[str, Any]:
    dataset, table, df = _load(session, owner_id, dataset_id, table_name)
    try:
        result = eda.temporal(df, date_column, measure, freq, agg, ma_window)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return to_native({"table": table.name, "analysis": result})


@router.get("/{dataset_id}/tables/{table_name}/eda/groups")
def eda_groups(
    dataset_id: str, table_name: str, measure: str, group: str,
    session: Session = Depends(get_db), owner_id: str = Depends(require_workspace),
) -> dict[str, Any]:
    dataset, table, df = _load(session, owner_id, dataset_id, table_name)
    try:
        return to_native({"table": table.name, "analysis": eda.group_comparison(df, measure, group)})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{dataset_id}/tables/{table_name}/missingness")
def missingness(
    dataset_id: str, table_name: str,
    session: Session = Depends(get_db), owner_id: str = Depends(require_workspace),
) -> dict[str, Any]:
    dataset, table, df = _load(session, owner_id, dataset_id, table_name)
    return to_native({"table": table.name, "analysis": eda.missingness(df)})


@router.post("/{dataset_id}/stats/test")
def run_stats_test(
    dataset_id: str, payload: StatsTestRequest,
    session: Session = Depends(get_db), owner_id: str = Depends(require_workspace),
) -> dict[str, Any]:
    dataset, table, df = _load(session, owner_id, dataset_id, payload.table_name)
    try:
        result = stats.run_test(
            df, payload.test, payload.measure, payload.group, payload.group_b, payload.mu, payload.alpha
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _record(session, dataset, "stats_test", payload.model_dump(),
            {"test": result["label"], "p_value": result["p_value"]})
    return to_native({"table": table.name, "analysis": result})


@router.post("/{dataset_id}/stats/regression")
def run_regression(
    dataset_id: str, payload: RegressionRequest,
    session: Session = Depends(get_db), owner_id: str = Depends(require_workspace),
) -> dict[str, Any]:
    dataset, table, df = _load(session, owner_id, dataset_id, payload.table_name)
    predictors = payload.predictors or [
        c for c in _numeric_columns(table) if c != payload.target
    ][:8]
    try:
        result = stats.ols_regression(df, payload.target, predictors, payload.include_intercept)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _record(session, dataset, "regression", payload.model_dump(),
            {"r_squared": result["r_squared"], "n": result["n"]})
    return to_native({"table": table.name, "analysis": result})


@router.get("/{dataset_id}/agriculture")
def agriculture(
    dataset_id: str, table: str | None = None,
    session: Session = Depends(get_db), owner_id: str = Depends(require_workspace),
) -> dict[str, Any]:
    dataset = ds_service.get_dataset(session, owner_id, dataset_id)
    ds_service.apply_mappings(session, dataset)
    if table:
        target = ds_service.get_table(dataset, table)
    else:
        target = _best_table(dataset, "agriculture")
    if target is None:
        raise HTTPException(
            status_code=422,
            detail=(
                "No table in this dataset contains both a production quantity and the supporting "
                "fields needed for agricultural analytics. Map a quantity column to enable it."
            ),
        )
    df = ds_service.load_clean(dataset, target.name)
    return to_native({**agri.analyze(df, target.profile or {}, target.name), "table": target.name})


@router.get("/{dataset_id}/business")
def business_analysis(
    dataset_id: str, table: str | None = None,
    session: Session = Depends(get_db), owner_id: str = Depends(require_workspace),
) -> dict[str, Any]:
    dataset = ds_service.get_dataset(session, owner_id, dataset_id)
    ds_service.apply_mappings(session, dataset)
    if table:
        target = ds_service.get_table(dataset, table)
    else:
        target = _best_table(dataset, "business")
    if target is None:
        raise HTTPException(
            status_code=422,
            detail=(
                "No table contains a revenue/amount field (or price and quantity to derive it), "
                "so commercial analytics cannot run."
            ),
        )
    df = ds_service.load_clean(dataset, target.name)
    return to_native({**business.analyze(df, target.profile or {}, target.name), "table": target.name})


@router.get("/{dataset_id}/insights")
def discovery(
    dataset_id: str,
    session: Session = Depends(get_db), owner_id: str = Depends(require_workspace),
) -> dict[str, Any]:
    dataset = ds_service.get_dataset(session, owner_id, dataset_id)
    ds_service.apply_mappings(session, dataset)
    items = []
    for table in dataset.tables:
        items.append(
            {
                "name": table.name,
                "df": ds_service.load_clean(dataset, table.name),
                "profile": table.profile or {},
                "quality": table.quality or {},
            }
        )
    result = insights.discover(items)
    return to_native({"dataset": dataset.name, **result})


@router.post("/{dataset_id}/simulate")
def run_simulation(
    dataset_id: str, payload: SimulationRequest,
    session: Session = Depends(get_db), owner_id: str = Depends(require_workspace),
) -> dict[str, Any]:
    dataset, table, df = _load(session, owner_id, dataset_id, payload.table_name)
    if payload.custom_formula:
        raise HTTPException(
            status_code=400,
            detail="Custom formulas are not executed. Use the documented levers so the arithmetic stays auditable.",
        )
    try:
        result = simulate.simulate(
            df, table.profile or {}, table.name, payload.target_metric, payload.assumptions, payload.baseline
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _record(session, dataset, "simulation", payload.model_dump(), {})
    return to_native({"table": table.name, "analysis": result})


@router.get("/{dataset_id}/tables/{table_name}/ml-suggestions")
def ml_suggestions(
    dataset_id: str, table_name: str,
    session: Session = Depends(get_db), owner_id: str = Depends(require_workspace),
) -> dict[str, Any]:
    dataset, table, df = _load(session, owner_id, dataset_id, table_name)
    profile = table.profile or {}
    numeric = [c["name"] for c in profile.get("columns", []) if "numeric" in c and c.get("distinct", 0) > 3]
    cats = [c["name"] for c in profile.get("columns", []) if c.get("role") in {"category", "grade", "boolean"} and 2 <= c.get("distinct", 0) <= 10]
    dates = [c["name"] for c in profile.get("columns", []) if c.get("role") == "date"]
    return to_native(
        {
            "table": table.name,
            "rows": len(df),
            "numeric": numeric,
            "categorical": cats,
            "dates": dates,
            "enough_rows_for_modelling": len(df) >= 30,
        }
    )
