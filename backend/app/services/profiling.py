"""Column and table profiling.

Profiling is deliberately descriptive: it reports what is in the data and
flags things worth a human look. It does not silently repair anything.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from .roles import infer_role, safe_float

SAMPLE_ROWS_FOR_CHECKS = 20_000
TOP_VALUES = 10


def _numeric_summary(series: pd.Series) -> dict[str, Any]:
    clean = series.dropna()
    if clean.empty:
        return {}
    desc = clean.describe(percentiles=[0.25, 0.5, 0.75, 0.05, 0.95])
    q1, q3 = float(desc["25%"]), float(desc["75%"])
    iqr = q3 - q1
    lower, upper = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    outliers = int(((clean < lower) | (clean > upper)).sum()) if iqr > 0 else 0
    mode_series = clean.mode()
    return {
        "mean": safe_float(desc["mean"]),
        "median": safe_float(desc["50%"]),
        "mode": safe_float(mode_series.iloc[0]) if not mode_series.empty else None,
        "std": safe_float(desc["std"]),
        "variance": safe_float(clean.var()),
        "min": safe_float(desc["min"]),
        "max": safe_float(desc["max"]),
        "q1": safe_float(q1),
        "q3": safe_float(q3),
        "p05": safe_float(desc["5%"]),
        "p95": safe_float(desc["95%"]),
        "iqr": safe_float(iqr),
        "skew": safe_float(clean.skew()),
        "kurtosis": safe_float(clean.kurtosis()),
        "zeros": int((clean == 0).sum()),
        "negatives": int((clean < 0).sum()),
        "outlier_count": outliers,
        "outlier_pct": round(outliers / len(clean) * 100, 3) if len(clean) else 0.0,
        "outlier_bounds": [safe_float(lower), safe_float(upper)],
        "distinct": int(clean.nunique()),
    }


def _categorical_summary(series: pd.Series) -> dict[str, Any]:
    clean = series.dropna()
    if clean.empty:
        return {"top_values": [], "distinct": 0}
    counts = clean.astype(str).value_counts().head(TOP_VALUES)
    return {
        "top_values": [
            {"value": str(idx), "count": int(cnt), "pct": round(cnt / len(clean) * 100, 2)}
            for idx, cnt in counts.items()
        ],
        "distinct": int(clean.nunique()),
    }


def _consistency_checks(series: pd.Series) -> dict[str, Any]:
    """Case/whitespace variants and numeric-string anomalies."""
    issues: list[dict[str, Any]] = []
    clean = series.dropna()
    if clean.empty:
        return {"issues": issues}
    if pd.api.types.is_object_dtype(clean) or pd.api.types.is_string_dtype(clean):
        as_str = clean.astype(str)
        stripped = as_str.str.strip()
        if (stripped != as_str).sum() > 0:
            issues.append(
                {
                    "kind": "whitespace",
                    "count": int((stripped != as_str).sum()),
                    "message": "Values contain leading/trailing whitespace.",
                }
            )
        lowered = stripped.str.lower()
        if lowered.nunique() < stripped.nunique():
            variants = stripped.nunique() - lowered.nunique()
            example = ""
            for _, group in stripped.groupby(lowered, sort=False):
                distinct = group.unique()
                if len(distinct) > 1:
                    example = " / ".join(f"'{value}'" for value in distinct[:2])
                    break
            message = (
                f"Values differ only by letter case (e.g. {example})."
                if example
                else "Values differ only by letter case."
            )
            issues.append({"kind": "case_variants", "count": variants, "message": message})
        numeric_like = stripped.str.fullmatch(r"-?\d+(\.\d+)?").mean()
        if 0.5 < numeric_like < 1.0:
            issues.append(
                {
                    "kind": "mixed_types",
                    "count": int(len(stripped) * (1 - numeric_like)),
                    "message": "Column mixes numbers with non-numeric text.",
                }
            )
    return {"issues": issues}


def profile_column(name: str, series: pd.Series, n_rows: int) -> dict[str, Any]:
    non_null = int(series.notna().sum())
    missing = int(n_rows - non_null)
    unique = int(series.nunique(dropna=True))
    unique_ratio = unique / non_null if non_null else 0.0
    role = infer_role(name, series, unique_ratio)

    col: dict[str, Any] = {
        "name": name,
        "dtype": str(series.dtype),
        "role": role["role"],
        "role_confidence": role["confidence"],
        "role_reason": role["reason"],
        "unit": role["unit"],
        "non_null": non_null,
        "missing": missing,
        "missing_pct": round(missing / n_rows * 100, 2) if n_rows else 0.0,
        "distinct": unique,
        "unique_ratio": round(unique_ratio, 4),
        "is_constant": unique <= 1 and non_null > 0,
        "is_candidate_key": unique_ratio >= 0.999 and non_null == n_rows and n_rows > 1,
        "sample_values": [
            v.isoformat() if hasattr(v, "isoformat") else v
            for v in series.dropna().head(5).tolist()
        ],
    }
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        col["numeric"] = _numeric_summary(series)
    else:
        col.update(_categorical_summary(series))
        if pd.api.types.is_datetime64_any_dtype(series):
            nn = series.dropna()
            col["date_range"] = [nn.min().isoformat(), nn.max().isoformat()] if len(nn) else None
        else:
            # Try dates for object columns so the temporal engine can use them.
            sample = series.dropna().head(SAMPLE_ROWS_FOR_CHECKS)
            if len(sample) and not sample.astype(str).str.fullmatch(r"-?\d+(\.\d+)?").mean() > 0.8:
                parsed = pd.to_datetime(sample.astype(str), errors="coerce", format="mixed")
                if parsed.notna().mean() >= 0.8:
                    col["date_range"] = [parsed.min().isoformat(), parsed.max().isoformat()]
    checks = _consistency_checks(series.head(SAMPLE_ROWS_FOR_CHECKS))
    if checks["issues"]:
        col["consistency_issues"] = checks["issues"]

    # Suspicious values by role (flags only; never auto-deleted).
    flags: list[str] = []
    numeric_summary = col.get("numeric")
    if numeric_summary:
        if role["role"] in {"quantity", "money", "price", "cost", "area", "yield", "margin"}:
            if numeric_summary.get("negatives", 0) > 0:
                flags.append(f"{numeric_summary['negatives']} negative value(s) in a quantity/money field")
        if numeric_summary.get("zeros", 0) == non_null and non_null > 0:
            flags.append("All values are zero")
        if abs(numeric_summary.get("skew") or 0) > 3:
            flags.append("Highly skewed distribution")
    if flags:
        col["flags"] = flags
    return col


def profile_frame(df: pd.DataFrame, table_name: str) -> dict[str, Any]:
    n_rows, n_cols = df.shape
    dup_rows = int(df.duplicated().sum())
    columns = [profile_column(str(c), df[c], n_rows) for c in df.columns]

    datetimes = []
    for col in columns:
        if col["role"] == "date" and col.get("date_range"):
            datetimes.append({"column": col["name"], "range": col["date_range"]})

    return {
        "table": table_name,
        "n_rows": int(n_rows),
        "n_columns": int(n_cols),
        "duplicate_rows": dup_rows,
        "duplicate_pct": round(dup_rows / n_rows * 100, 3) if n_rows else 0.0,
        "memory_bytes": int(df.memory_usage(deep=True).sum()),
        "columns": columns,
        "date_columns": datetimes,
        "numeric_columns": [c["name"] for c in columns if "numeric" in c],
        "categorical_columns": [c["name"] for c in columns if c["role"] in {"category", "text", "crop", "customer", "segment", "grade", "boolean"}],
    }
