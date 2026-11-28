"""Scenario simulation: arithmetic must be exact and stated."""

from __future__ import annotations

import pandas as pd
import pytest

from backend.app.services import profiling, simulate


def sales() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "quantity_kg": [100.0, 200.0],
            "price_per_kg": [10.0, 10.0],
            "revenue": [1000.0, 2000.0],
            "cost": [600.0, 1200.0],
            "buyer_id": ["C1", "C2"],
        }
    )


def profile():
    return profiling.profile_frame(sales(), "sales")


def test_price_and_volume_multipliers_are_exact():
    result = simulate.simulate(sales(), profile(), "sales", "revenue", {"price_change_pct": 10, "volume_change_pct": -5})
    assert result["baseline"]["value"] == pytest.approx(3000)
    assert result["scenario"]["value"] == pytest.approx(3000 * 1.10 * 0.95)
    assert result["delta"]["absolute"] == pytest.approx(135)
    assert result["delta"]["pct"] == pytest.approx(0.045)


def test_gross_margin_subtracts_adjusted_cost():
    result = simulate.simulate(
        sales(), profile(), "sales", "gross_margin",
        {"price_change_pct": 10, "cost_change_pct": 5},
    )
    assert result["baseline"]["value"] == pytest.approx(3000 - 1800)
    assert result["scenario"]["value"] == pytest.approx(3300 - 1800 * 1.05)


def test_zero_assumptions_reproduce_baseline():
    result = simulate.simulate(sales(), profile(), "sales", "revenue", {})
    assert result["scenario"]["value"] == pytest.approx(result["baseline"]["value"])
    assert result["delta"]["absolute"] == pytest.approx(0)


def test_sensitivity_covers_both_directions_and_tornado_sorted():
    result = simulate.simulate(sales(), profile(), "sales", "revenue", {"price_change_pct": 0})
    price_row = next(r for r in result["sensitivity"] if r["lever"] == "price_change_pct")
    assert price_row["points"][0]["change_pct"] == -20.0
    assert price_row["points"][-1]["value"] == pytest.approx(3000 * 1.2)
    swings = [r["swing"] for r in result["sensitivity"]]
    assert swings == sorted(swings, reverse=True)
    assert {"down", "up", "label"} <= set(result["tornado"][0])


def test_wastage_lever_reduces_saleable_output():
    df = sales()
    df["harvested_kg"] = 1000.0
    df["rejected_kg"] = 100.0
    prof = profiling.profile_frame(df, "sales")
    result = simulate.simulate(df, prof, "sales", "revenue", {"wastage_change_pct": 50})
    # wastage goes 10% -> 15%, so saleable factor = 0.85 / 0.90
    assert result["scenario"]["value"] == pytest.approx(3000 * (0.85 / 0.90), rel=1e-6)
    assert result["scenario"]["wastage_rate"] == pytest.approx(0.15)


def test_filters_restrict_the_baseline():
    result = simulate.simulate(sales(), profile(), "sales", "revenue", {}, {"buyer_id": "C2"})
    assert result["baseline"]["value"] == pytest.approx(2000)
    assert result["filters"]


def test_impossible_metric_is_rejected():
    with pytest.raises(ValueError, match="cannot be computed"):
        simulate.simulate(sales(), profile(), "sales", "yield", {})


def test_interpretation_and_formula_are_populated():
    result = simulate.simulate(sales(), profile(), "sales", "revenue", {"price_change_pct": 5})
    assert "3,000.00" in result["formula"] or "3150" in result["formula"].replace(",", "")
    assert result["interpretation"]
    assert result["caveats"]
    assert "not a prediction" in result["interpretation"] or "not a prediction" in " ".join(result["caveats"])
