"""Transparent what-if simulation.

The simulation is arithmetic on observed baselines with explicit multipliers.
It is not a forecast and not a causal model: every output is derived from the
stated assumptions and the formula is shown with the actual numbers in place.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from .utils import fmt, pct, safe_div, to_native

LEVER_LABELS = {
    "price_change_pct": "Realised selling price",
    "volume_change_pct": "Sales volume / production",
    "cost_change_pct": "Operating cost",
    "wastage_change_pct": "Wastage / rejection",
}


def _find(profile: dict[str, Any], tokens: tuple[str, ...], roles: tuple[str, ...] = ()) -> str | None:
    for col in profile.get("columns", []):
        name = col["name"].lower()
        if roles and col.get("role") not in roles:
            continue
        if tokens and not any(t in name for t in tokens):
            continue
        return col["name"]
    return None


def _num(df: pd.DataFrame, col: str | None) -> pd.Series | None:
    if not col or col not in df.columns:
        return None
    return pd.to_numeric(df[col], errors="coerce")


def baseline_metrics(df: pd.DataFrame, profile: dict[str, Any]) -> dict[str, Any]:
    revenue_col = _find(profile, ("revenue", "sales_value", "turnover"), ("money",))
    price_col = _find(profile, (), ("price",))
    qty_col = _find(profile, ("quantity", "qty", "units", "volume", "sold", "kg"), ("quantity",))
    cost_col = _find(profile, (), ("cost",))
    produced = _find(profile, ("harvest", "production"), ("quantity", "measure")) or qty_col
    rejected = _find(profile, ("reject", "waste", "cull"), ("quantity", "measure", "grade"))
    area_col = _find(profile, (), ("area",))
    saleable = _find(profile, ("saleable", "sellable"), ("quantity", "measure"))

    revenue = _num(df, revenue_col)
    derived = []
    if revenue is None and price_col and qty_col:
        price_series = _num(df, price_col)
        quantity_series = _num(df, qty_col)
        if price_series is not None and quantity_series is not None:
            revenue = price_series * quantity_series
            derived.append("revenue = price x quantity")
    units = _num(df, qty_col)
    cost = _num(df, cost_col)
    produced_series = _num(df, produced)
    rejected_series = _num(df, rejected)
    area = _num(df, area_col)
    saleable_series = _num(df, saleable)

    total_revenue = float(revenue.sum()) if revenue is not None and revenue.notna().any() else None
    total_units = float(units.sum()) if units is not None and units.notna().any() else None
    total_cost = float(cost.sum()) if cost is not None and cost.notna().any() else None
    total_produced = float(produced_series.sum()) if produced_series is not None else None
    total_rejected = float(rejected_series.sum()) if rejected_series is not None else None
    total_area = float(area.sum()) if area is not None else None
    total_saleable = float(saleable_series.sum()) if saleable_series is not None else None

    wastage_rate = safe_div(total_rejected, total_produced) if total_rejected is not None and total_produced else None
    output = total_saleable if total_saleable is not None else total_produced
    return {
        "revenue": total_revenue,
        "units": total_units,
        "cost": total_cost,
        "produced": total_produced,
        "rejected": total_rejected,
        "area": total_area,
        "saleable": total_saleable,
        "wastage_rate": wastage_rate,
        "unit_price": safe_div(total_revenue, total_units) if total_revenue and total_units else None,
        "unit_cost": safe_div(total_cost, total_units) if total_cost and total_units else None,
        "yield_per_area": safe_div(output, total_area) if output and total_area else None,
        "derived": derived,
        "columns": {
            "revenue": revenue_col,
            "price": price_col,
            "quantity": qty_col,
            "cost": cost_col,
            "produced": produced,
            "rejected": rejected,
            "area": area_col,
            "saleable": saleable,
        },
    }


def _apply(
    base: dict[str, Any],
    target: str,
    price_change: float,
    volume_change: float,
    cost_change: float,
    wastage_change: float,
) -> dict[str, Any]:
    revenue = base["revenue"] or 0.0
    cost = base["cost"] or 0.0
    units = base["units"]
    wastage = base["wastage_rate"]

    saleable_factor = 1.0
    if wastage is not None:
        new_wastage = min(0.99, max(0.0, wastage * (1 + wastage_change)))
        saleable_factor = (1 - new_wastage) / (1 - wastage) if wastage < 1 else 1.0
    else:
        new_wastage = None

    revenue_scenario = revenue * (1 + price_change) * (1 + volume_change) * saleable_factor
    units_scenario = (units * (1 + volume_change) * saleable_factor) if units is not None else None
    cost_scenario = cost * (1 + cost_change)

    if target == "revenue":
        value = revenue_scenario
    elif target == "gross_margin":
        value = revenue_scenario - cost_scenario
    elif target == "contribution":
        value = revenue_scenario - cost_scenario
    elif target == "yield":
        value = (base["yield_per_area"] or 0.0) * (1 + volume_change) * saleable_factor
    else:
        value = revenue_scenario

    return {
        "revenue": revenue_scenario,
        "units": units_scenario,
        "cost": cost_scenario,
        "served_wastage_rate": new_wastage,
        "saleable_factor": saleable_factor,
        "value": value,
    }


def _baseline_value(base: dict[str, Any], target: str) -> float | None:
    if target == "revenue":
        return base["revenue"]
    if target in {"gross_margin", "contribution"}:
        if base["revenue"] is None or base["cost"] is None:
            return None
        return base["revenue"] - base["cost"]
    if target == "yield":
        return base["yield_per_area"]
    return None


def simulate(
    df: pd.DataFrame,
    profile: dict[str, Any],
    table_name: str,
    target: str,
    assumptions: dict[str, float],
    filters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    working = df
    applied_filters: list[str] = []
    if filters:
        for column, value in filters.items():
            if column in working.columns and value not in (None, ""):
                before = len(working)
                working = working[working[column].astype(str) == str(value)]
                applied_filters.append(f"{column} = '{value}' ({len(working):,} of {before:,} rows)")
    if working.empty:
        raise ValueError("The selected filters leave no rows; nothing can be simulated.")

    base = baseline_metrics(working, profile)
    baseline_value = _baseline_value(base, target)
    if baseline_value is None:
        raise ValueError(
            f"The baseline {target} cannot be computed from this table. "
            "Required fields are missing (see the detected columns in the response)."
        )

    def clamp(value: float | None) -> float:
        try:
            return float(value or 0.0)
        except (TypeError, ValueError):
            return 0.0

    price_change = clamp(assumptions.get("price_change_pct")) / 100
    volume_change = clamp(assumptions.get("volume_change_pct")) / 100
    cost_change = clamp(assumptions.get("cost_change_pct")) / 100
    wastage_change = clamp(assumptions.get("wastage_change_pct")) / 100

    scenario = _apply(base, target, price_change, volume_change, cost_change, wastage_change)
    delta = scenario["value"] - baseline_value
    delta_pct = safe_div(delta, abs(baseline_value)) if baseline_value else None

    # One-at-a-time sensitivity at -20% .. +20%
    steps = [-0.2, -0.1, 0.0, 0.1, 0.2]
    sensitivity = []
    for lever in ("price_change_pct", "volume_change_pct", "cost_change_pct", "wastage_change_pct"):
        row = {"lever": lever, "label": LEVER_LABELS[lever], "points": []}
        for step in steps:
            args = dict(
                price_change=price_change,
                volume_change=volume_change,
                cost_change=cost_change,
                wastage_change=wastage_change,
            )
            args[{"price_change_pct": "price_change", "volume_change_pct": "volume_change",
                  "cost_change_pct": "cost_change", "wastage_change_pct": "wastage_change"}[lever]] = step
            value = _apply(base, target, **args)["value"]
            row["points"].append({"change_pct": round(step * 100, 1), "value": value})
        row["impact_low"] = row["points"][0]["value"] - baseline_value
        row["impact_high"] = row["points"][-1]["value"] - baseline_value
        row["swing"] = abs(row["impact_high"] - row["impact_low"])
        sensitivity.append(row)
    sensitivity.sort(key=lambda r: -r["swing"])

    formula_parts = ["baseline"]
    if price_change:
        formula_parts.append(f"x (1 + {price_change:+.1%} price)")
    if volume_change:
        formula_parts.append(f"x (1 + {volume_change:+.1%} volume)")
    if base["wastage_rate"] is not None and wastage_change:
        formula_parts.append(f"x saleable-factor {scenario['saleable_factor']:.4f}")
    if target in {"gross_margin", "contribution"} and (cost_change or True):
        formula_parts.append(f"- cost {fmt(scenario['cost'])}")

    top_lever = sensitivity[0] if sensitivity else None
    return to_native(
        {
            "table": table_name,
            "target_metric": target,
            "filters": applied_filters,
            "assumptions": {
                "price_change_pct": price_change * 100,
                "volume_change_pct": volume_change * 100,
                "cost_change_pct": cost_change * 100,
                "wastage_change_pct": wastage_change * 100,
            },
            "baseline": {
                "value": baseline_value,
                "revenue": base["revenue"],
                "cost": base["cost"],
                "units": base["units"],
                "unit_price": base["unit_price"],
                "wastage_rate": base["wastage_rate"],
                "yield_per_area": base["yield_per_area"],
            },
            "scenario": {
                "value": scenario["value"],
                "revenue": scenario["revenue"],
                "cost": scenario["cost"],
                "units": scenario["units"],
                "wastage_rate": scenario["served_wastage_rate"],
            },
            "delta": {"absolute": delta, "pct": delta_pct},
            "sensitivity": sensitivity,
            "tornado": [
                {
                    "lever": row["lever"],
                    "label": row["label"],
                    "down": row["impact_low"],
                    "up": row["impact_high"],
                }
                for row in sensitivity
            ],
            "formula": (
                f"{target.replace('_', ' ').title()} = {fmt(baseline_value)} "
                + " ".join(formula_parts[1:])
                + f" = {fmt(scenario['value'])}"
            ),
            "interpretation": (
                f"Under the stated assumptions the {target.replace('_', ' ')} moves from "
                f"{fmt(baseline_value)} to {fmt(scenario['value'])} "
                f"({delta:+,.2f}{f', {delta_pct:+.1%}' if delta_pct is not None else ''}). "
                + (
                    f"{top_lever['label']} has the largest influence on this metric "
                    f"(a ±20% change moves it by {fmt(top_lever['swing'])}). "
                    if top_lever
                    else ""
                )
                + "This is a deterministic restatement of the assumptions, not a prediction of what will happen."
            ),
            "detected_columns": base["columns"],
            "derived_measures": base["derived"],
            "method": (
                "Deterministic scenario arithmetic: observed baseline totals multiplied by the stated "
                "assumption factors, with wastage applied as a saleable-output factor. Sensitivity varies "
                "each lever alone across -20% to +20% while holding the others at their stated values."
            ),
            "caveats": [
                "Assumptions are user inputs, not estimated elasticities; the model does not know how price affects demand.",
                "Changing several levers at once can be inconsistent with market reality (e.g. raising price and volume together).",
                "Simulation results are hypothetical and must be labelled as such in any report.",
                "Fixed and variable costs are not separated, so cost changes scale all observed cost.",
            ],
        }
    )
