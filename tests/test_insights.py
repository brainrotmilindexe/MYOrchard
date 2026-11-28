"""Discovery engine: every insight must be grounded in computed numbers."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from backend.app.services import insights, profiling


def dataset_frame() -> pd.DataFrame:
    rng = np.random.default_rng(13)
    n = 180
    buyers = [f"C{i:02d}" for i in range(6)]
    # Deliberately concentrated revenue: C00 dominates.
    weights = [0.45, 0.2, 0.12, 0.1, 0.08, 0.05]
    buyer = rng.choice(buyers, n, p=weights)
    price = rng.normal(40, 4, n)
    qty = rng.integers(50, 150, n).astype(float)
    cost = qty * rng.normal(20, 2, n)
    return pd.DataFrame(
        {
            "order_date": pd.date_range("2021-01-01", periods=n, freq="MS"),
            "buyer_id": buyer,
            "product": rng.choice(["Alphonso", "Kesar"], n),
            "quantity_kg": qty,
            "price_per_kg": price,
            "revenue": qty * price,
            "cost": cost,
        }
    )


@pytest.fixture(scope="module")
def discovered():
    df = dataset_frame()
    profile = profiling.profile_frame(df, "sales")
    return insights.discover([{"name": "sales", "df": df, "profile": profile, "quality": {}}])


def test_insights_are_ranked_and_non_empty(discovered):
    assert discovered["generated"] >= 2
    scores = [i["score"] for i in discovered["insights"]]
    assert scores == sorted(scores, reverse=True)


def test_every_insight_has_method_result_and_limitations(discovered):
    for insight in discovered["insights"]:
        assert insight["question"]
        assert insight["method"]
        assert insight["result"]
        assert insight["interpretation"]
        assert insight["limitations"]
        assert 0 <= insight["score"] <= 100


def test_concentration_insight_uses_actual_numbers(discovered):
    df = dataset_frame()
    total = df["revenue"].sum()
    top_share = df.groupby("buyer_id")["revenue"].sum().max() / total
    concentration = next(i for i in discovered["insights"] if i["category"] == "customer")
    assert concentration["result"]["top1_share"] == pytest.approx(top_share, rel=1e-6)


def test_growth_insight_matches_first_last_periods(discovered):
    growth = next(i for i in discovered["insights"] if "growth" in i["id"])
    df = dataset_frame()
    monthly = df.set_index("order_date")["revenue"].resample("MS").sum()
    expected = (monthly.iloc[-1] - monthly.iloc[0]) / monthly.iloc[0]
    # engine compares per-product totals? it uses monthly trend from business module
    assert growth["result"]["revenue_change"] == pytest.approx(expected, rel=1e-6)


def test_insight_ids_are_unique(discovered):
    ids = [i["id"] for i in discovered["insights"]]
    assert len(ids) == len(set(ids))


def test_tables_without_measures_are_documented():
    df = pd.DataFrame({"name": ["a", "b", "c"], "comment": ["x", "y", "z"]})
    profile = profiling.profile_frame(df, "notes")
    result = insights.discover([{"name": "notes", "df": df, "profile": profile, "quality": {}}])
    assert result["coverage_notes"]
    assert "only profiling" in result["coverage_notes"][0]


def test_quality_issues_become_confidence_weighted_insights():
    df = pd.DataFrame({"season": ["S1", None, None, None] * 10, "revenue": [1.0, 2.0, None, 4.0] * 10})
    profile = profiling.profile_frame(df, "t")
    quality = {
        "issues": [
            {"severity": "high", "category": "completeness", "column": "season", "message": "70% missing."}
        ]
    }
    result = insights.discover([{"name": "t", "df": df, "profile": profile, "quality": quality}])
    quality_insights = [i for i in result["insights"] if i["category"] == "data quality"]
    assert quality_insights
    assert quality_insights[0]["result"]["severity"] == "high"
