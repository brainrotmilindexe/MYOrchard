"""Documented, reproducible cleaning operations.

Every operation returns the transformed frame, the number of affected rows and
a human-readable summary. The caller appends a :class:`CleaningStep` so the
dataset's processing history is complete and the raw data is never touched.
"""

from __future__ import annotations

import re
from typing import Any

import numpy as np
import pandas as pd

from . import frames


class CleaningError(ValueError):
    pass


def _require_column(df: pd.DataFrame, column: str | None) -> str:
    if not column:
        raise CleaningError("A column is required for this operation")
    if column not in df.columns:
        raise CleaningError(f"Column '{column}' does not exist")
    return column


def drop_duplicates(df: pd.DataFrame, params: dict[str, Any]) -> tuple[pd.DataFrame, int, str]:
    subset = params.get("columns") or None
    if subset:
        missing = [c for c in subset if c not in df.columns]
        if missing:
            raise CleaningError(f"Unknown subset columns: {missing}")
    before = len(df)
    out = df.drop_duplicates(subset=subset, keep=params.get("keep", "first")).reset_index(drop=True)
    removed = before - len(out)
    scope = f"on {', '.join(subset)}" if subset else "across all columns"
    return out, removed, f"Removed {removed} duplicate row(s) {scope}."


def fill_missing(df: pd.DataFrame, params: dict[str, Any]) -> tuple[pd.DataFrame, int, str]:
    column = _require_column(df, params.get("column"))
    strategy = params.get("strategy", "median")
    out = df.copy()
    is_numeric = pd.api.types.is_numeric_dtype(out[column])
    valid = {"constant", "mode", "ffill", "bfill"} | ({"mean", "median"} if is_numeric else set())
    if strategy not in valid:
        raise CleaningError(
            f"Strategy '{strategy}' is not valid for column '{column}' "
            "(numeric strategies need a numeric column)"
        )
    filled = int(out[column].isna().sum())
    if filled == 0:
        return out, 0, f"No missing values in '{column}'; nothing changed."
    if strategy == "constant":
        value = params.get("value")
        if value is None:
            raise CleaningError("A constant fill value is required")
        out[column] = out[column].fillna(value)
    elif strategy == "mean" and pd.api.types.is_numeric_dtype(out[column]):
        out[column] = out[column].fillna(out[column].mean())
    elif strategy == "median" and pd.api.types.is_numeric_dtype(out[column]):
        out[column] = out[column].fillna(out[column].median())
    elif strategy == "mode":
        modes = out[column].mode()
        if modes.empty:
            raise CleaningError("Cannot compute a mode for an all-missing column")
        out[column] = out[column].fillna(modes.iloc[0])
    elif strategy == "ffill":
        out[column] = out[column].ffill()
    elif strategy == "bfill":
        out[column] = out[column].bfill()
    else:
        raise CleaningError(
            f"Strategy '{strategy}' is not valid for column '{column}' "
            "(numeric strategies need a numeric column)"
        )
    remaining = int(out[column].isna().sum())
    return out, filled, (
        f"Filled {filled} missing value(s) in '{column}' using {strategy}"
        + (f"; {remaining} remain (e.g. outside the series for ffill/bfill)." if remaining else ".")
    )


def drop_missing(df: pd.DataFrame, params: dict[str, Any]) -> tuple[pd.DataFrame, int, str]:
    columns = params.get("columns") or ([params["column"]] if params.get("column") else None)
    if columns:
        missing = [c for c in columns if c not in df.columns]
        if missing:
            raise CleaningError(f"Unknown columns: {missing}")
    how = params.get("how", "any")
    before = len(df)
    out = df.dropna(subset=columns, how=how).reset_index(drop=True)
    removed = before - len(out)
    return out, removed, f"Removed {removed} row(s) with missing values in {columns or 'any column'}."


def convert_type(df: pd.DataFrame, params: dict[str, Any]) -> tuple[pd.DataFrame, int, str]:
    column = _require_column(df, params.get("column"))
    target = params.get("target", "numeric")
    out = df.copy()
    before = out[column]
    if target == "numeric":
        converted = pd.to_numeric(before.astype("string").str.replace(",", "", regex=False), errors="coerce")
    elif target == "datetime":
        converted = pd.to_datetime(before.astype("string"), errors="coerce", format="mixed")
    elif target == "string":
        converted = before.astype("string")
    elif target == "category":
        converted = before.astype("category")
    elif target == "boolean":
        mapping = {"true": True, "false": False, "yes": True, "no": False, "1": True, "0": False}
        converted = before.astype("string").str.lower().map(mapping)
    else:
        raise CleaningError(f"Unsupported target type '{target}'")
    failed = int(converted.isna().sum() - before.isna().sum())
    out[column] = converted
    return out, failed, (
        f"Converted '{column}' to {target}; {failed} value(s) could not be converted and became missing."
    )


def normalize_category(df: pd.DataFrame, params: dict[str, Any]) -> tuple[pd.DataFrame, int, str]:
    column = _require_column(df, params.get("column"))
    mode = params.get("mode", "trim_lower")
    mapping = params.get("mapping") or {}
    out = df.copy()
    series = out[column]
    before = series.astype("string")
    if mapping:
        out[column] = series.replace(mapping)
    elif mode == "trim_lower":
        out[column] = series.astype("string").str.strip().str.lower()
    elif mode == "title":
        out[column] = series.astype("string").str.strip().str.title()
    elif mode == "upper":
        out[column] = series.astype("string").str.strip().str.upper()
    elif mode == "snake":
        out[column] = (
            series.astype("string")
            .str.strip()
            .str.replace(r"[^A-Za-z0-9]+", "_", regex=True)
            .str.lower()
            .str.strip("_")
        )
    else:
        raise CleaningError(f"Unsupported normalization mode '{mode}'")
    changed = int((out[column].astype("string") != before).fillna(False).sum())
    return out, changed, f"Normalized {changed} value(s) in '{column}' ({mode})."


def clip_outliers(df: pd.DataFrame, params: dict[str, Any]) -> tuple[pd.DataFrame, int, str]:
    """Winsorize a numeric column at documented quantile bounds.

    Outliers are flagged by the profiler and are never removed automatically;
    this operation replaces extreme values with the bound instead of dropping
    rows, and only runs when the user asks for it.
    """
    column = _require_column(df, params.get("column"))
    lower_q = float(params.get("lower_quantile", 0.01))
    upper_q = float(params.get("upper_quantile", 0.99))
    if not (0 <= lower_q < upper_q <= 1):
        raise CleaningError("Quantiles must satisfy 0 <= lower < upper <= 1")
    out = df.copy()
    series = pd.to_numeric(out[column], errors="coerce")
    lo, hi = series.quantile(lower_q), series.quantile(upper_q)
    if pd.isna(lo) or pd.isna(hi):
        raise CleaningError(f"Column '{column}' has no numeric values to clip")
    changed = int(((series < lo) | (series > hi)).sum())
    out[column] = series.clip(lo, hi)
    return out, changed, (
        f"Clipped {changed} value(s) in '{column}' to the "
        f"{lower_q:.0%}-{upper_q:.0%} range [{lo:.4g}, {hi:.4g}] (winsorization)."
    )


def rename_column(df: pd.DataFrame, params: dict[str, Any]) -> tuple[pd.DataFrame, int, str]:
    column = _require_column(df, params.get("column"))
    new_name = str(params.get("new_name") or "").strip()
    if not new_name:
        raise CleaningError("A new column name is required")
    if new_name in df.columns:
        raise CleaningError(f"Column '{new_name}' already exists")
    out = df.rename(columns={column: new_name})
    return out, len(df), f"Renamed '{column}' to '{new_name}'."


def strip_whitespace(df: pd.DataFrame, params: dict[str, Any]) -> tuple[pd.DataFrame, int, str]:
    columns = params.get("columns") or [
        c for c in df.columns if df[c].dtype == object or pd.api.types.is_string_dtype(df[c])
    ]
    out = df.copy()
    changed = 0
    for col in columns:
        if col not in out.columns:
            continue
        as_str = out[col].astype("string")
        stripped = as_str.str.strip()
        changed += int((stripped != as_str).fillna(False).sum())
        out[col] = stripped
    return out, changed, f"Stripped whitespace in {len(columns)} text column(s); {changed} value(s) changed."


def parse_dates(df: pd.DataFrame, params: dict[str, Any]) -> tuple[pd.DataFrame, int, str]:
    column = _require_column(df, params.get("column"))
    out = df.copy()
    before_missing = int(out[column].isna().sum())
    out[column] = pd.to_datetime(out[column].astype("string"), errors="coerce", format="mixed")
    failed = int(out[column].isna().sum()) - before_missing
    return out, failed, f"Parsed '{column}' as dates; {failed} value(s) could not be parsed."


OPERATIONS = {
    "drop_duplicates": drop_duplicates,
    "fill_missing": fill_missing,
    "drop_missing": drop_missing,
    "convert_type": convert_type,
    "normalize_category": normalize_category,
    "clip_outliers": clip_outliers,
    "rename_column": rename_column,
    "strip_whitespace": strip_whitespace,
    "parse_dates": parse_dates,
}


def apply_operation(
    dataset_id: str, table_name: str, operation: str, params: dict[str, Any], preview: bool = False
) -> tuple[pd.DataFrame, int, str]:
    if operation == "reset_table":
        df = frames.load_frame(dataset_id, table_name, "raw")
        return df, len(df), "Restored the table from the original uploaded data."

    if operation not in OPERATIONS:
        raise CleaningError(f"Unknown operation '{operation}'")

    df = frames.load_frame(dataset_id, table_name, "clean")
    out, affected, summary = OPERATIONS[operation](df, params or {})
    if preview:
        return out, affected, summary
    frames.save_frame(dataset_id, table_name, out, "clean")
    return out, affected, summary


def preview_diff(before: pd.DataFrame, after: pd.DataFrame, limit: int = 10) -> list[dict[str, Any]]:
    """Show changed cells so users can inspect transformations before applying."""
    diffs: list[dict[str, Any]] = []
    common_cols = [c for c in before.columns if c in after.columns]
    for idx in range(min(len(before), len(after))):
        row_diff: dict[str, Any] = {"row_index": idx, "changed": {}}
        for col in common_cols:
            old, new = before.at[idx, col], after.at[idx, col]
            if (pd.isna(old) and pd.isna(new)):
                continue
            if old != new:
                row_diff["changed"][col] = {
                    "before": None if pd.isna(old) else (old.isoformat() if hasattr(old, "isoformat") else old),
                    "after": None if pd.isna(new) else (new.isoformat() if hasattr(new, "isoformat") else new),
                }
        if row_diff["changed"]:
            diffs.append(row_diff)
            if len(diffs) >= limit:
                break
    return diffs
