"""Pydantic request/response models."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class DatasetSummary(BaseModel):
    id: str
    name: str
    description: str = ""
    source: str = "upload"
    domain: str = "general"
    status: str = "ready"
    created_at: str
    updated_at: str
    tables: int
    rows: int
    columns: int
    quality_score: float | None = None


class DatasetDetail(DatasetSummary):
    table_details: list[dict[str, Any]] = []
    lineage: list[dict[str, Any]] = []


class RenameDatasetRequest(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=2000)


class MappingItem(BaseModel):
    table_name: str
    column: str
    role: str
    unit: str | None = None


class MappingUpdate(BaseModel):
    mappings: list[MappingItem]


class CleaningRequest(BaseModel):
    table_name: str
    operation: Literal[
        "drop_duplicates",
        "fill_missing",
        "drop_missing",
        "convert_type",
        "normalize_category",
        "clip_outliers",
        "rename_column",
        "strip_whitespace",
        "parse_dates",
        "reset_table",
    ]
    params: dict[str, Any] = {}
    preview: bool = False


class StatsTestRequest(BaseModel):
    table_name: str
    test: Literal[
        "auto",
        "one_sample_ttest",
        "two_sample_ttest",
        "welch_ttest",
        "paired_ttest",
        "mann_whitney",
        "wilcoxon",
        "anova",
        "kruskal",
        "chi_square",
        "correlation",
    ] = "auto"
    measure: str | None = None
    group: str | None = None
    group_b: str | None = None
    mu: float = 0.0
    alpha: float = 0.05


class RegressionRequest(BaseModel):
    table_name: str
    target: str
    predictors: list[str] = []
    include_intercept: bool = True


class TrainRequest(BaseModel):
    table_name: str
    task: Literal["regression", "classification", "clustering", "forecast", "anomaly"]
    target: str | None = None
    features: list[str] = []
    algorithm: str | None = None
    time_column: str | None = None
    horizon: int = 6
    test_fraction: float = Field(default=0.25, ge=0.1, le=0.5)
    n_clusters: int = Field(default=3, ge=2, le=12)


class PredictRequest(BaseModel):
    model_run_id: str
    records: list[dict[str, Any]]


class SimulationRequest(BaseModel):
    table_name: str
    baseline: dict[str, str] = {}
    assumptions: dict[str, float] = {}
    target_metric: Literal["revenue", "gross_margin", "contribution", "yield"] = "revenue"
    custom_formula: str | None = None


class QueryParams(BaseModel):
    limit: int = 50
    offset: int = 0
    sort: str | None = None
    order: Literal["asc", "desc"] = "asc"
    search: str | None = None
