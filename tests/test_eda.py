"""Exploratory engine: statistics, correlations and time series."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from backend.app.services import eda, profiling


def sales() -> pd.DataFrame:
    rng = np.random.default_rng(2)
    n = 120
    dates = pd.date_range("2022-01-01", periods=n, freq="MS")
    qty = rng.integers(10, 100, n).astype(float)
    price = rng.normal(50, 5, n)
    return pd.DataFrame(
        {
            "month": dates,
            "region": rng.choice(["north", "south", "east"], n),
            "qty": qty,
            "price": price,
            "revenue": qty * price,
        }
    )


def test_univariate_matches_pandas():
    df = pd.DataFrame({"x": [1.0, 2, 3, 4, 100]})
    result = eda.univariate(df, "x")
    assert result["stats"]["mean"] == pytest.approx(df["x"].mean())
    assert result["stats"]["median"] == 3.0
    assert result["stats"]["max"] == 100
    assert result["box"]["outlier_count"] == 1
    assert sum(b["count"] for b in result["histogram"]) == 5
    assert "distribution is" in result["interpretation"]


def test_univariate_categorical_frequencies():
    df = pd.DataFrame({"crop": ["a", "a", "b", "c"]})
    result = eda.univariate(df, "crop")
    assert result["kind"] == "categorical"
    assert result["frequencies"][0] == {"value": "a", "count": 2, "pct": 50.0}
    assert result["stats"]["distinct"] == 3


def test_correlation_matrix_matches_numpy():
    df = sales()
    result = eda.correlation_matrix(df, ["qty", "price", "revenue"])
    expected = df[["qty", "price", "revenue"]].corr().values
    assert np.allclose(np.array(result["matrix"]), np.round(expected, 4), atol=1e-4)
    assert result["pairs"][0]["abs_r"] >= result["pairs"][-1]["abs_r"]
    assert result["interpretation"]


def test_bivariate_reports_r_squared_and_spearman():
    df = pd.DataFrame({"x": np.arange(1, 31, dtype=float)})
    df["y"] = 4 * df["x"] - 2
    result = eda.bivariate_numeric(df, "x", "y")
    assert result["pearson"]["r"] == pytest.approx(1.0)
    assert result["spearman"]["rho"] == pytest.approx(1.0)
    assert result["linear_fit"]["slope"] == pytest.approx(4.0)
    assert "very strong positive" in result["interpretation"]


def test_group_comparison_returns_all_groups():
    df = sales()
    result = eda.group_comparison(df, "revenue", "region")
    assert len(result["groups"]) == 3
    assert sum(g["count"] for g in result["groups"]) == len(df)
    assert "ANOVA" in result["interpretation"]


def test_temporal_aggregation_and_growth():
    df = pd.DataFrame(
        {"date": pd.date_range("2020-01-01", periods=24, freq="MS"), "value": np.arange(1, 25, dtype=float)}
    )
    result = eda.temporal(df, "date", "value", "ME", "sum", 3)
    assert len(result["points"]) == 24
    assert result["summary"]["first"] == 1
    assert result["summary"]["last"] == 24
    assert result["summary"]["change_pct"] == pytest.approx(23.0)
    assert result["summary"]["peak"]["value"] == 24
    assert result["points"][0]["moving_average"] is not None
    assert result["seasonality"]  # >= 24 monthly points produces a month index


def test_missingness_counts():
    df = pd.DataFrame({"a": [1, None, 3, None], "b": [1, 2, 3, 4]})
    result = eda.missingness(df)
    assert result["missing_cells"] == 2
    assert result["complete_rows"] == 2
    assert result["by_column"][0]["column"] == "a"


def test_overview_selects_analyses_from_types():
    df = sales()
    profile = profiling.profile_frame(df, "sales")
    result = eda.overview(df, profile)
    assert result["shape"] == {"rows": 120, "columns": 5}
    assert result["variable_mix"]["numeric"] >= 3
    assert any(s["analysis"] == "temporal" for s in result["suggestions"])
    assert result["correlations"]["top_pairs"]


def test_pca_explained_variance_sums_correctly():
    df = sales()
    result = eda.pca_analysis(df, ["qty", "price", "revenue"], 2)
    cumulative = result["cumulative_variance"][-1]
    assert 0 < cumulative <= 1.0001
    assert len(result["loadings"]) == 3


def test_change_point_detection_finds_level_shift():
    series = pd.Series(
        list(np.random.default_rng(4).normal(10, 0.2, 10)) + list(np.random.default_rng(5).normal(30, 0.2, 10)),
        index=pd.date_range("2020-01-01", periods=20, freq="MS"),
    )
    points = eda.detect_change_points(series)
    assert points
    assert any(p["shift_pct"] > 50 for p in points)
