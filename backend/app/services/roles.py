"""Semantic role inference for columns.

The analytical modules never assume fixed column names. Instead every column
receives an inferred *role* (what the variable means) with a confidence and a
human-readable reason. Users can override any inference through the mapping
API, and the overrides are always applied afterwards.

Roles
-----
identifier   key-like column (unique, id-ish name)
date         parseable date/time
boolean      two-valued flag
measure      numeric metric
money        monetary amount
price        unit price
quantity     mass/volume/unit count
area         land area
yield        productivity per area
cost         cost amount
margin       profit/margin
grade        quality grade or rejection indicator
crop         crop/variety/product
customer     customer/buyer entity
segment      grouping attribute
category     low-cardinality categorical
text         free text
number       numeric with no stronger semantic match
"""

from __future__ import annotations

import re
from typing import Any

import numpy as np
import pandas as pd

ID_PATTERN = re.compile(r"(^id$|_id$|^id_|[a-z]id$|code|key|sku|ref)", re.I)
DATE_TOKENS = (
    "date", "day", "month", "year", "period", "time", "timestamp", "season",
    "week", "quarter", "fy", "harvest_on", "sold_on",
)
MONEY_TOKENS = (
    "revenue", "sales_value", "turnover", "amount", "income", "value", "billing",
    "invoice_total", "gmv", "receipts",
)
COST_TOKENS = ("cost", "expense", "spend", "expenditure", "overhead", "opex")
PRICE_TOKENS = ("price", "rate", "tariff", "unit_value", "asp")
MARGIN_TOKENS = ("margin", "profit", "contribution", "ebitda", "net_income")
QUANTITY_TOKENS = (
    "qty", "quantity", "kg", "kgs", "gram", "tonne", "ton", "litre", "liter",
    "volume", "units", "sold", "shipped", "weight", "packed", "collected",
)
AREA_TOKENS = ("acre", "hectare", "hectar", "sqm", "field_size", "plot_size", "land_area", "area_", "_area")
YIELD_TOKENS = ("yield", "productivity", "per_acre", "per_hectare", "per_tree")
QUALITY_TOKENS = (
    "grade", "quality", "reject", "waste", "defect", "damage", "spoilage",
    "shrinkage", "cull", "discard", "unsaleable",
)
CROP_TOKENS = ("crop", "variety", "varietal", "cultivar", "product", "item", "species", "sku_name")
CUSTOMER_TOKENS = ("customer", "buyer", "client", "account", "party", "vendor_name", "retailer")
SEGMENT_TOKENS = ("segment", "channel", "region", "market", "district", "state", "zone", "branch", "territory")
BOOL_VALUES = {"true", "false", "yes", "no", "y", "n", "1", "0"}


def _has(name: str, tokens: tuple[str, ...] | re.Pattern[str]) -> bool:
    low = name.lower()
    if isinstance(tokens, re.Pattern):
        return bool(tokens.search(low))
    return any(t in low for t in tokens)


def _numeric(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _date_like(series: pd.Series) -> tuple[bool, float]:
    """Return (is_date, unparseable_fraction) for object/string columns."""
    non_null = series.dropna()
    if non_null.empty:
        return False, 0.0
    sample = non_null.head(2000)
    if not (pd.api.types.is_object_dtype(sample) or pd.api.types.is_string_dtype(sample)):
        return False, 0.0
    as_str = sample.astype(str)
    # Reject numeric-only strings such as "2011" being treated as epoch dates.
    if as_str.str.fullmatch(r"-?\d+(\.\d+)?").mean() > 0.8:
        return False, 0.0
    parsed = pd.to_datetime(as_str, errors="coerce", format="mixed", utc=False)
    ok = float(parsed.notna().mean())
    return ok >= 0.8, round(1.0 - ok, 4)


def infer_role(name: str, series: pd.Series, unique_ratio: float) -> dict[str, Any]:
    """Infer a semantic role for one column.

    Returns ``{"role", "confidence", "reason", "unit"}``.
    """
    low = name.lower()
    n = int(series.notna().sum())
    numeric = _numeric(series)

    if _has(low, ID_PATTERN) and (unique_ratio >= 0.95 or n == 0):
        return {
            "role": "identifier",
            "confidence": 0.9,
            "reason": "Column name and near-unique values indicate a key.",
            "unit": None,
        }

    if pd.api.types.is_datetime64_any_dtype(series):
        return {"role": "date", "confidence": 0.98, "reason": "Stored as a datetime.", "unit": None}
    if _has(low, DATE_TOKENS) and not numeric:
        is_date, fail = _date_like(series)
        if is_date:
            conf = 0.95 if "date" in low else 0.8
            reason = "Name suggests a date and values parse as dates."
            if fail > 0:
                reason += f" {fail:.1%} of values did not parse."
            return {"role": "date", "confidence": conf, "reason": reason, "unit": None}

    if pd.api.types.is_bool_dtype(series):
        return {"role": "boolean", "confidence": 0.95, "reason": "Boolean values.", "unit": None}
    if not numeric:
        vals = series.dropna().astype(str).str.lower().unique()
        if 0 < len(vals) <= 3 and set(vals) <= BOOL_VALUES:
            return {"role": "boolean", "confidence": 0.7, "reason": "Two/three-state flag values.", "unit": None}

    if _has(low, YIELD_TOKENS) and numeric:
        return {"role": "yield", "confidence": 0.85, "reason": "Name indicates a productivity ratio.", "unit": "kg/area"}
    if _has(low, MARGIN_TOKENS) and numeric:
        return {"role": "margin", "confidence": 0.8, "reason": "Name indicates a profit or margin measure.", "unit": None}
    if _has(low, PRICE_TOKENS) and numeric:
        return {"role": "price", "confidence": 0.85, "reason": "Name indicates a unit price.", "unit": "currency/unit"}
    if _has(low, COST_TOKENS) and numeric:
        return {"role": "cost", "confidence": 0.85, "reason": "Name indicates a cost or expense.", "unit": "currency"}
    if _has(low, MONEY_TOKENS) and numeric:
        return {"role": "money", "confidence": 0.85, "reason": "Name indicates a monetary amount.", "unit": "currency"}
    if _has(low, AREA_TOKENS) and numeric:
        unit = "acre" if "acre" in low else "hectare" if ("hectare" in low or low.endswith("ha")) else "area"
        return {"role": "area", "confidence": 0.8, "reason": "Name indicates land area.", "unit": unit}
    if _has(low, QUANTITY_TOKENS) and numeric:
        return {"role": "quantity", "confidence": 0.8, "reason": "Name indicates a quantity or mass.", "unit": "unit"}
    if _has(low, QUALITY_TOKENS):
        return {"role": "grade", "confidence": 0.75, "reason": "Name indicates quality, grade or rejection.", "unit": None}
    if _has(low, CROP_TOKENS) and not numeric:
        return {"role": "crop", "confidence": 0.8, "reason": "Name indicates a crop, variety or product.", "unit": None}
    if _has(low, CUSTOMER_TOKENS) and not numeric:
        return {"role": "customer", "confidence": 0.75, "reason": "Name indicates a customer or buyer.", "unit": None}
    if _has(low, SEGMENT_TOKENS) and not numeric:
        return {"role": "segment", "confidence": 0.6, "reason": "Name indicates a segment or grouping.", "unit": None}

    if numeric:
        return {"role": "measure", "confidence": 0.6, "reason": "Numeric column with no stronger semantic match.", "unit": None}

    n_unique = int(series.nunique(dropna=True))
    if n_unique <= 30:
        return {"role": "category", "confidence": 0.6, "reason": f"Low cardinality text ({n_unique} values).", "unit": None}
    return {"role": "text", "confidence": 0.5, "reason": "High-cardinality text.", "unit": None}


ROLE_GROUPS: dict[str, tuple[str, ...]] = {
    "measures": ("measure", "money", "price", "quantity", "area", "yield", "cost", "margin"),
    "amounts": ("money", "price", "cost", "margin"),
    "dimensions": ("crop", "customer", "segment", "category", "grade", "boolean", "text"),
    "dates": ("date",),
}


def columns_with_role(profile: dict[str, Any], roles: tuple[str, ...]) -> list[str]:
    return [
        col["name"]
        for col in profile.get("columns", [])
        if col.get("role") in roles
    ]


def pick_role(profile: dict[str, Any], preferred: tuple[str, ...]) -> str | None:
    """Return the first column whose role appears in ``preferred`` (ordered)."""
    for role in preferred:
        for col in profile.get("columns", []):
            if col.get("role") == role:
                return col["name"]
    return None


def is_numeric_series(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def safe_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    if np.isnan(f) or np.isinf(f):
        return None
    return f
