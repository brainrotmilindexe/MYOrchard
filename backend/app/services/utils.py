"""Small shared helpers."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd


def to_native(obj: Any) -> Any:
    """Recursively convert numpy/pandas types into JSON-serialisable values."""
    if obj is None:
        return None
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        value = float(obj)
        return None if (math.isnan(value) or math.isinf(value)) else value
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, (pd.Timestamp,)):
        return obj.isoformat()
    if isinstance(obj, dict):
        return {str(k): to_native(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [to_native(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return [to_native(v) for v in obj.tolist()]
    return obj


def fmt(value: float | None, digits: int = 2) -> str:
    """Format a number for prose, tolerating None/NaN."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "n/a"
    abs_v = abs(value)
    if abs_v >= 1_000_000:
        return f"{value / 1_000_000:,.{digits}f}M"
    if abs_v >= 10_000:
        return f"{value / 1_000:,.{digits}f}k"
    return f"{value:,.{digits}f}"


def pct(value: float | None, digits: int = 1) -> str:
    if value is None:
        return "n/a"
    return f"{value * 100:,.{digits}f}%"


def safe_div(numerator: float, denominator: float) -> float | None:
    if denominator in (0, None) or numerator is None:
        return None
    return numerator / denominator


def sample_frame(df: pd.DataFrame, max_rows: int = 2000, random_state: int = 42) -> pd.DataFrame:
    if len(df) <= max_rows:
        return df
    return df.sample(n=max_rows, random_state=random_state)
