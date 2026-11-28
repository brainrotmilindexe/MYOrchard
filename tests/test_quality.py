"""Data-quality scoring: transparent and arithmetically reproducible."""

from __future__ import annotations

import pandas as pd

from backend.app.services import profiling, quality


def clean_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "season": [f"S{i}" for i in range(20)],
            "revenue": [100.0 + i * 10 for i in range(20)],
            "crop": ["Mango"] * 10 + ["Banana"] * 10,
        }
    )


def dirty_frame() -> pd.DataFrame:
    rows = {
        "season": ["S1", "S1", "S2", "S3", None] * 6,
        "revenue": [100, 100, None, 300, 400] * 6,
        "crop": ["Mango", "mango", "Mango ", "MANGO", None] * 6,
    }
    return pd.DataFrame(rows)


def test_clean_data_scores_full_marks():
    profile = profiling.profile_frame(clean_frame(), "t")
    result = quality.score_table(profile)
    assert result["score"] >= 95
    assert result["grade"] == "A"
    assert result["issue_counts"]["high"] == 0


def test_dirty_data_scores_lower_and_lists_issues():
    profile = profiling.profile_frame(dirty_frame(), "t")
    result = quality.score_table(profile)
    assert result["score"] < 90
    assert result["issues"]
    assert result["issue_counts"]["high"] >= 1
    categories = {issue["category"] for issue in result["issues"]}
    assert "completeness" in categories
    assert "uniqueness" in categories or "consistency" in categories


def test_score_is_recomputable_from_components():
    profile = profiling.profile_frame(dirty_frame(), "t")
    result = quality.score_table(profile)
    expected = 100 * sum(result["weights"][k] * result["components"][k] for k in result["weights"])
    assert abs(result["score"] - expected) < 0.05
    assert result["formula"]


def test_relationship_integrity_reduces_score():
    profile = profiling.profile_frame(clean_frame(), "t")
    broken = [
        {
            "parent_table": "buyers",
            "parent_column": "buyer_id",
            "child_table": "t",
            "child_column": "season",
            "overlap_pct": 40.0,
            "orphan_pct": 60.0,
        }
    ]
    with_rel = quality.score_table(profile, broken)
    without = quality.score_table(profile, [])
    assert with_rel["components"]["integrity"] < without["components"]["integrity"]
    assert any(i["category"] == "integrity" for i in with_rel["issues"])


def test_grade_bands():
    assert quality._grade(95)[0] == "A"
    assert quality._grade(82)[0] == "B"
    assert quality._grade(71)[0] == "C"
    assert quality._grade(61)[0] == "D"
    assert quality._grade(20)[0] == "E"


def test_empty_table_is_heavily_penalised():
    profile = profiling.profile_frame(pd.DataFrame({"a": []}), "empty")
    result = quality.score_table(profile)
    assert result["score"] == 0
    assert any(i["message"] == "Table has no rows." for i in result["issues"])
