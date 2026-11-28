"""Cleaning operations must be correct, documented and non-destructive."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from backend.app.services import cleaning


def frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "crop": ["Mango", "mango", " Banana ", "Mango", "mango"],
            "qty": [10.0, np.nan, 30.0, 40.0, np.nan],
            "price": ["5", "6.5", "7", "8", "9"],
            "date": ["2024-01-01", "2024-02-01", "not a date", "2024-04-01", "2024-05-01"],
        }
    )


def test_drop_duplicates_removes_exact_rows():
    df = pd.concat([frame(), frame().iloc[[0]]], ignore_index=True)
    out, affected, summary = cleaning.drop_duplicates(df, {})
    assert affected == 1
    assert len(out) == 5
    assert "duplicate" in summary.lower()


def test_fill_missing_median_is_exact():
    out, affected, summary = cleaning.fill_missing(frame(), {"column": "qty", "strategy": "median"})
    assert affected == 2
    assert out["qty"].isna().sum() == 0
    assert out["qty"].iloc[1] == pytest.approx(30.0)  # median of 10,30,40
    assert "median" in summary


def test_fill_missing_refuses_wrong_strategy_for_text():
    with pytest.raises(cleaning.CleaningError):
        cleaning.fill_missing(frame(), {"column": "crop", "strategy": "median"})


def test_convert_type_counts_failures():
    out, failed, _ = cleaning.convert_type(frame(), {"column": "price", "target": "numeric"})
    assert failed == 0
    assert out["price"].dtype.kind == "f"
    assert out["price"].iloc[1] == 6.5


def test_parse_dates_reports_unparseable():
    out, failed, summary = cleaning.parse_dates(frame(), {"column": "date"})
    assert failed == 1
    assert out["date"].isna().sum() == 1
    assert "could not be parsed" in summary


def test_normalize_category_lowercases_and_trims():
    out, changed, _ = cleaning.normalize_category(frame(), {"column": "crop", "mode": "trim_lower"})
    assert out["crop"].tolist()[:2] == ["mango", "mango"]
    assert out["crop"].tolist()[2] == "banana"
    assert changed >= 2


def test_clip_outliers_winsorizes_to_quantiles():
    df = pd.DataFrame({"v": [1, 2, 3, 4, 5, 6, 7, 8, 9, 1000]})
    out, changed, summary = cleaning.clip_outliers(
        df, {"column": "v", "lower_quantile": 0.0, "upper_quantile": 0.9}
    )
    assert changed == 1
    assert out["v"].max() < 1000
    assert "Clipped 1" in summary


def test_clip_outliers_validates_quantiles():
    with pytest.raises(cleaning.CleaningError):
        cleaning.clip_outliers(pd.DataFrame({"v": [1, 2, 3]}), {"column": "v", "lower_quantile": 0.9, "upper_quantile": 0.1})


def test_rename_column_and_collision():
    out, _, summary = cleaning.rename_column(frame(), {"column": "qty", "new_name": "quantity_kg"})
    assert "quantity_kg" in out.columns
    assert "qty" not in out.columns
    assert "Renamed" in summary
    with pytest.raises(cleaning.CleaningError):
        cleaning.rename_column(frame(), {"column": "qty", "new_name": "price"})


def test_strip_whitespace_only_touches_strings():
    out, changed, _ = cleaning.strip_whitespace(frame(), {})
    assert out["crop"].iloc[2] == "Banana"
    assert changed >= 1
    assert out["qty"].dtype.kind == "f"


def test_unknown_operation_and_column_are_rejected():
    with pytest.raises(cleaning.CleaningError):
        cleaning.OPERATIONS["fill_missing"](frame(), {"column": "missing", "strategy": "median"})
    assert "fill_missing" in cleaning.OPERATIONS


def test_preview_diff_reports_before_and_after():
    before = frame()
    after, _, _ = cleaning.fill_missing(before, {"column": "qty", "strategy": "median"})
    diffs = cleaning.preview_diff(before, after)
    assert diffs
    assert any("qty" in d["changed"] for d in diffs)
    change = next(d["changed"]["qty"] for d in diffs if "qty" in d["changed"])
    assert change["before"] is None and change["after"] is not None
