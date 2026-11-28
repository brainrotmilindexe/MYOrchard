"""Profiling and semantic role inference."""

from __future__ import annotations

import numpy as np
import pandas as pd

from backend.app.services import profiling, roles


def sample() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "harvested_kg": [100.0, 220.0, 180.0, 300.0],
            "price_per_kg": [12.5, 13.0, 12.0, 12.8],
            "invoice_date": ["2024-01-05", "2024-02-05", "2024-03-05", "2024-04-05"],
            "buyer_name": ["Alpha", "Beta", "Alpha", "Gamma"],
            "crop_name": ["Mango", "Mango", "Banana", "Mango"],
            "acres_allocated": [1.0, 1.5, 2.0, 2.5],
            "revenue": [1250.0, 2860.0, 2160.0, 3840.0],
            "note": ["a", "b", "c", "d"],
        }
    )


def test_role_inference_covers_common_semantics():
    df = sample()
    profile = profiling.profile_frame(df, "t")
    by_name = {c["name"]: c for c in profile["columns"]}

    assert by_name["harvested_kg"]["role"] == "quantity"
    assert by_name["price_per_kg"]["role"] == "price"
    assert by_name["invoice_date"]["role"] == "date"
    assert by_name["buyer_name"]["role"] == "customer"
    assert by_name["crop_name"]["role"] == "crop"
    assert by_name["acres_allocated"]["role"] == "area"
    assert by_name["revenue"]["role"] == "money"
    assert by_name["revenue"]["role_confidence"] > 0.5
    assert by_name["revenue"]["role_reason"]


def test_role_length_tokens_are_not_substring_traps():
    # 'harvested_kg' contains the letters 'ha' but is a quantity, not an area.
    assert roles.infer_role("harvested_kg", pd.Series([1.0, 2.0, 3.0]), 0.1)["role"] == "quantity"
    assert roles.infer_role("hectares", pd.Series([1.0, 2.0, 3.0]), 0.1)["role"] == "area"


def test_identifier_requires_uniqueness():
    unique = pd.Series([f"S{i}" for i in range(50)])
    repeated = pd.Series(["B01"] * 50)
    assert roles.infer_role("season_id", unique, 1.0)["role"] == "identifier"
    assert roles.infer_role("season_id", repeated, 0.02)["role"] != "identifier"


def test_numeric_summary_values():
    series = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0, 100.0])
    col = profiling.profile_column("value", series, len(series))
    num = col["numeric"]
    assert num["mean"] == 19.166666666666668 or abs(num["mean"] - 19.1667) < 0.001
    assert num["median"] == 3.5
    assert num["min"] == 1.0
    assert num["max"] == 100.0
    assert num["outlier_count"] >= 1
    assert num["skew"] > 1


def test_missing_and_duplicate_detection():
    df = pd.DataFrame({"a": [1, 1, 2], "b": [None, None, "x"]})
    profile = profiling.profile_frame(df, "t")
    assert profile["duplicate_rows"] == 1
    assert profile["columns"][1]["missing"] == 2
    assert profile["columns"][1]["missing_pct"] == round(2 / 3 * 100, 2)


def test_consistency_checks_detect_case_variants():
    df = pd.DataFrame({"crop": ["Mango", "mango", "Mango "]})
    profile = profiling.profile_frame(df, "t")
    kinds = {issue["kind"] for issue in profile["columns"][0]["consistency_issues"]}
    assert "case_variants" in kinds


def test_negative_quantity_is_flagged():
    df = pd.DataFrame({"harvested_kg": [100.0, -20.0, 50.0]})
    col = profiling.profile_column("harvested_kg", df["harvested_kg"], 3)
    assert any("negative" in flag for flag in col.get("flags", []))


def test_constant_column_is_detected():
    df = pd.DataFrame({"v": [5.0, 5.0, 5.0]})
    profile = profiling.profile_frame(df, "t")
    assert profile["columns"][0]["is_constant"] is True


def test_date_range_reported_for_object_dates():
    profile = profiling.profile_frame(sample(), "t")
    date_col = next(c for c in profile["columns"] if c["name"] == "invoice_date")
    assert date_col["date_range"][0].startswith("2024-01-05")
    assert any(d["column"] == "invoice_date" for d in profile["date_columns"])


def test_profile_reports_memory_and_shape():
    profile = profiling.profile_frame(sample(), "sales")
    assert profile["n_rows"] == 4
    assert profile["n_columns"] == 8
    assert profile["memory_bytes"] > 0
    assert np.isclose(sum(c["missing"] for c in profile["columns"]), 0)
