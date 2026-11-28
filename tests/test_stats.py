"""Statistical engine: verify numbers against known results."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from scipy import stats as sps

from backend.app.services import stats


def test_one_sample_ttest_matches_scipy():
    values = [10.2, 9.8, 10.5, 10.1, 9.7, 10.3, 10.0, 9.9]
    df = pd.DataFrame({"yield": values})
    result = stats.run_test(df, "one_sample_ttest", "yield", None, None, 10.0, 0.05)

    reference = sps.ttest_1samp(values, 10.0)
    assert result["statistic"] == pytest.approx(reference.statistic, rel=1e-9)
    assert result["p_value"] == pytest.approx(reference.pvalue, rel=1e-9)
    assert result["purpose"]
    assert result["assumptions"]["normality"]["test"] in {"Shapiro-Wilk", "skewness heuristic"}
    assert result["limitations"]


def test_two_groups_effect_size_direction_and_magnitude():
    df = pd.DataFrame(
        {"price": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10], "group": ["low"] * 5 + ["high"] * 5}
    )
    result = stats.run_test(df, "welch_ttest", "price", "group", None, 0, 0.05)
    assert result["significant"] is True
    assert result["details"]["group_a"] == "low"
    assert result["details"]["difference"] == pytest.approx(-5.0)
    d = result["effect_size"]["value"]
    assert d is not None and d < -2  # mean difference of 5 SDs is large
    assert "statistically detectable" in result["interpretation"]


def test_auto_selection_for_two_levels_and_three_levels():
    two = pd.DataFrame({"v": np.arange(20, dtype=float), "g": ["a"] * 10 + ["b"] * 10})
    assert stats.run_test(two, "auto", "v", "g", None, 0, 0.05)["test"] == "welch_ttest"

    three = pd.DataFrame(
        {"v": np.arange(30, dtype=float), "g": ["a"] * 10 + ["b"] * 10 + ["c"] * 10}
    )
    assert stats.run_test(three, "auto", "v", "g", None, 0, 0.05)["test"] == "anova"


def test_anova_matches_scipy_and_eta_squared_range():
    rng = np.random.default_rng(7)
    groups = {"a": rng.normal(10, 1, 40), "b": rng.normal(12, 1, 40), "c": rng.normal(14, 1, 40)}
    df = pd.DataFrame(
        {"height": np.concatenate(list(groups.values())),
         "block": sum(([k] * 40 for k in groups), [])}
    )
    result = stats.run_test(df, "anova", "height", "block", None, 0, 0.05)
    reference = sps.f_oneway(*groups.values())
    assert result["statistic"] == pytest.approx(reference.statistic, rel=1e-9)
    assert result["p_value"] < 0.001
    eta2 = result["effect_size"]["value"]
    assert 0 < eta2 < 1
    assert result["assumption_summary"]


def test_chi_square_known_table():
    table = pd.DataFrame(
        {
            "status": ["paid"] * 30 + ["unpaid"] * 70,
            "channel": (["retail"] * 20 + ["wholesale"] * 10) + (["retail"] * 30 + ["wholesale"] * 40),
        }
    )
    result = stats.run_test(table, "chi_square", None, "status", "channel", 0, 0.05)
    expected = sps.chi2_contingency(pd.crosstab(table["status"], table["channel"]))
    assert result["statistic"] == pytest.approx(expected[0], rel=1e-9)
    assert result["p_value"] == pytest.approx(expected[1], rel=1e-9)
    assert 0 <= result["effect_size"]["value"] <= 1
    assert result["details"]["n"] == 100


def test_perfect_correlation_detected():
    df = pd.DataFrame({"x": np.arange(1, 51, dtype=float)})
    df["y"] = 3 * df["x"] + 7
    result = stats.run_test(df, "correlation", "x", "y", None, 0, 0.05)
    assert result["statistic"] == pytest.approx(1.0)
    assert result["significant"] is True
    assert result["effect_size"]["value"] == pytest.approx(1.0)


def test_mann_whitney_is_nonparametric_and_reports_rank_effect():
    df = pd.DataFrame(
        {"score": [1, 2, 2, 3, 3, 4, 90, 91, 92, 93, 94, 95],
         "arm": ["control"] * 6 + ["treated"] * 6}
    )
    result = stats.run_test(df, "mann_whitney", "score", "arm", None, 0, 0.05)
    assert result["test"] == "mann_whitney"
    assert result["p_value"] < 0.05
    assert result["effect_size"]["name"] == "Rank-biserial correlation"
    assert result["effect_size"]["value"] is not None


def test_ols_recovers_known_coefficients():
    rng = np.random.default_rng(3)
    x1 = rng.normal(50, 10, 400)
    x2 = rng.normal(5, 2, 400)
    y = 4 * x1 - 3 * x2 + 12 + rng.normal(0, 1, 400)
    df = pd.DataFrame({"y": y, "x1": x1, "x2": x2})

    result = stats.ols_regression(df, "y", ["x1", "x2"])
    coefs = {c["variable"]: c["coefficient"] for c in result["coefficients"]}
    assert coefs["x1"] == pytest.approx(4, abs=0.2)
    assert coefs["x2"] == pytest.approx(-3, abs=0.5)
    assert coefs["const"] == pytest.approx(12, abs=6)
    assert result["r_squared"] > 0.95
    assert result["n"] == 400
    assert result["vif"]
    assert result["diagnostics"]["durbin_watson"] is not None
    assert result["residual_plot"]["fitted"]


def test_ols_flags_multicollinearity():
    rng = np.random.default_rng(11)
    x = rng.normal(0, 1, 100)
    df = pd.DataFrame({"y": 2 * x + rng.normal(0, 0.1, 100), "a": x, "b": x * 1.0001 + rng.normal(0, 1e-4, 100)})
    result = stats.ols_regression(df, "y", ["a", "b"])
    assert result["diagnostics"]["high_vif"], "collinear predictors should raise VIF"


def test_ols_encodes_categoricals():
    df = pd.DataFrame(
        {
            "y": [1, 2, 2, 3, 10, 11, 11, 12, 20, 21, 21, 22],
            "x": [1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3],
            "region": ["north"] * 4 + ["south"] * 4 + ["east"] * 4,
        }
    )
    result = stats.ols_regression(df, "y", ["x", "region"])
    assert any("encoded" in note for note in result["encoding_notes"])
    assert any(c["variable"].startswith("region_") for c in result["coefficients"])


def test_ols_rejects_missing_target():
    with pytest.raises(ValueError):
        stats.ols_regression(pd.DataFrame({"a": [1, 2, 3]}), "nope", ["a"])
