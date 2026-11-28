"""Agricultural analytics.

Activates only when the detected semantics support it. Every metric is
computed from real columns and each metric states which columns it needs; when
a denominator is missing the metric is omitted with an explanation rather than
guessed.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from .utils import fmt, pct, safe_div, to_native

ACRE_TO_HECTARE = 0.404686


def _find(profile: dict[str, Any], tokens: tuple[str, ...] = (), roles: tuple[str, ...] = ()) -> str | None:
    for col in profile.get("columns", []):
        name = col["name"].lower()
        if roles and col.get("role") not in roles:
            continue
        if tokens and not any(t in name for t in tokens):
            continue
        return col["name"]
    return None


def _numeric(df: pd.DataFrame, column: str | None) -> pd.Series | None:
    if not column or column not in df.columns:
        return None
    return pd.to_numeric(df[column], errors="coerce")


def _sum(series: pd.Series | None) -> float | None:
    if series is None or series.dropna().empty:
        return None
    return float(series.sum())


def _weighted_price(df: pd.DataFrame, price_col: str | None, qty_col: str | None) -> float | None:
    if not price_col:
        return None
    price = _numeric(df, price_col)
    if price is None:
        return None
    qty = _numeric(df, qty_col) if qty_col else None
    if qty is not None:
        mask = price.notna() & qty.notna() & (qty > 0)
        if mask.any():
            return float((price[mask] * qty[mask]).sum() / qty[mask].sum())
    return float(price.mean())


def analyze(df: pd.DataFrame, profile: dict[str, Any], table_name: str) -> dict[str, Any]:
    asserts: list[str] = []

    harvested_col = _find(profile, ("harvest", "production", "produced", "output"), ("quantity", "measure"))
    saleable_col = _find(profile, ("saleable", "sellable", "marketable", "graded"), ("quantity", "measure"))
    quantity_col = _find(profile, ("quantity", "qty", "volume", "units"), ("quantity",))
    rejected_col = _find(profile, ("reject", "waste", "cull", "damage", "spoilage", "shrink"), ("quantity", "measure", "grade"))
    area_col = _find(profile, (), ("area",))
    yield_col = _find(profile, (), ("yield",))
    variety_col = _find(profile, (), ("crop",))
    block_col = _find(profile, ("block", "field", "plot", "orchard", "farm"), ("category", "segment", "text", "identifier"))
    season_col = _find(profile, ("season", "year", "cycle", "harvest_year"), ("category", "segment", "measure"))
    price_col = _find(profile, (), ("price",))
    revenue_col = _find(profile, (), ("money",))
    cost_col = _find(profile, (), ("cost",))
    tree_col = _find(profile, ("tree", "plant", "vine"), ("measure", "quantity"))

    production = harvested_col or saleable_col or quantity_col
    explicit_production = bool(
        harvested_col
        or saleable_col
        or yield_col
        or (production and any(t in production.lower() for t in ("harvest", "production", "produce", "output", "yield", "crop")))
    )
    agricultural_context = bool(area_col or variety_col or block_col or tree_col or season_col)
    if not production or not explicit_production or not agricultural_context:
        return {
            "available": False,
            "table": table_name,
            "reason": (
                "This table does not carry an agricultural context. Agricultural analytics needs a "
                "production-type quantity (harvested/saleable/output) together with at least one of "
                "area, crop or variety, block/field, tree count or season. A generic sales quantity is "
                "not treated as crop production."
            ),
            "detected": {
                "production": None, "area": area_col, "variety": variety_col, "block": block_col,
            },
            "hint": "Map the production column's role to 'quantity' in the column mapping panel to enable this module.",
        }

    prod = _numeric(df, production)
    if prod is None or prod.dropna().empty:
        return {
            "available": False,
            "table": table_name,
            "reason": "The detected production column contains no numeric values.",
        }

    total_production = float(prod.sum())
    saleable = _sum(_numeric(df, saleable_col)) if saleable_col else None
    rejected = _sum(_numeric(df, rejected_col)) if rejected_col else None
    area = _sum(_numeric(df, area_col)) if area_col else None
    area_unit = next((c.get("unit") for c in profile["columns"] if c["name"] == area_col), None) if area_col else None
    area_is_hectare = bool(area_col and ("hectare" in area_col.lower() or area_unit == "hectare"))

    # Prefer saleable output when available: rejected fruit is not sellable production.
    effective_output = saleable if saleable is not None else total_production
    yield_per_area = safe_div(effective_output, area)
    yield_per_acre = None
    yield_per_ha = None
    if yield_per_area is not None:
        if area_is_hectare:
            yield_per_ha = yield_per_area
            yield_per_acre = yield_per_area * ACRE_TO_HECTARE
        else:
            yield_per_acre = yield_per_area
            yield_per_ha = yield_per_area / ACRE_TO_HECTARE

    wastage_rate = safe_div(rejected, total_production) if rejected is not None else None
    harvest_efficiency = safe_div(saleable, total_production) if saleable is not None else None
    trees = _sum(_numeric(df, tree_col)) if tree_col else None
    yield_per_tree = safe_div(effective_output, trees) if trees else None

    kpis = [
        {"key": "total_production", "label": "Total production", "value": total_production, "unit": "kg",
         "basis": f"sum({production})"},
        {"key": "saleable_output", "label": "Saleable output", "value": saleable, "unit": "kg",
         "basis": f"sum({saleable_col})" if saleable_col else "not available"},
        {"key": "rejected_output", "label": "Rejected output", "value": rejected, "unit": "kg",
         "basis": f"sum({rejected_col})" if rejected_col else "not available"},
        {"key": "wastage_rate", "label": "Rejection rate", "value": wastage_rate, "unit": "%", "format": "percent",
         "basis": "rejected / total production" if rejected is not None else "needs a rejection field"},
        {"key": "harvest_efficiency", "label": "Harvest efficiency", "value": harvest_efficiency, "unit": "%",
         "format": "percent", "basis": "saleable / total production" if saleable is not None else "needs a saleable field"},
        {"key": "area", "label": "Area", "value": area, "unit": "ha" if area_is_hectare else "acre",
         "basis": f"sum({area_col})" if area_col else "needs an area field"},
        {"key": "yield_per_acre", "label": "Yield per acre", "value": yield_per_acre, "unit": "kg/acre",
         "basis": "saleable output / area" if area_col else "needs an area field"},
        {"key": "yield_per_hectare", "label": "Yield per hectare", "value": yield_per_ha, "unit": "kg/ha",
         "basis": "converted from per-acre yield (1 acre = 0.404686 ha)" if area_col else "needs an area field"},
        {"key": "yield_per_tree", "label": "Yield per tree", "value": yield_per_tree, "unit": "kg/tree",
         "basis": "output / tree count" if trees else "needs a tree count field"},
    ]

    varieties: list[dict[str, Any]] = []
    variety_chart: list[dict[str, Any]] = []
    if variety_col:
        grouped = df.copy()
        grouped[production] = _numeric(grouped, production)
        agg_map: dict[str, tuple[str, str]] = {production: "sum"}
        for col in (saleable_col, rejected_col, area_col):
            if col and col != production:
                grouped[col] = _numeric(grouped, col)
                agg_map[col] = "sum"
        if revenue_col:
            grouped[revenue_col] = _numeric(grouped, revenue_col)
            agg_map[revenue_col] = "sum"
        summary = grouped.groupby(grouped[variety_col].astype(str)).agg(agg_map).reset_index()
        total = float(summary[production].sum()) or 1.0
        for _, row in summary.iterrows():
            share = float(row[production]) / total
            var_yield = None
            if area_col and row.get(area_col, 0):
                output = float(row[saleable_col]) if saleable_col and saleable_col in summary.columns else float(row[production])
                per_area = output / float(row[area_col])
                var_yield = per_area * ACRE_TO_HECTARE if area_is_hectare else per_area
            reject_rate = None
            if rejected_col and row.get(production):
                reject_rate = float(row[rejected_col]) / float(row[production]) if float(row[production]) else None
            varieties.append(
                {
                    "variety": str(row[variety_col]),
                    "production_kg": float(row[production]),
                    "share": round(share, 4),
                    "yield_per_acre": var_yield,
                    "rejection_rate": reject_rate,
                    "area": float(row[area_col]) if area_col and area_col in summary.columns else None,
                }
            )
        varieties.sort(key=lambda v: -v["production_kg"])
        variety_chart = [
            {"variety": v["variety"], "production_kg": v["production_kg"], "share": v["share"]}
            for v in varieties[:12]
        ]
        if varieties:
            top = varieties[0]
            asserts.append(
                f"'{top['variety']}' is the largest variety by production at {fmt(top['production_kg'])} kg "
                f"({pct(top['share'])} of total output)."
            )
            yields = [v for v in varieties if v["yield_per_acre"]]
            if len(yields) >= 2:
                best = max(yields, key=lambda v: v["yield_per_acre"])
                worst = min(yields, key=lambda v: v["yield_per_acre"])
                gap = safe_div(best["yield_per_acre"] - worst["yield_per_acre"], worst["yield_per_acre"])
                asserts.append(
                    f"Yield per acre ranges from {fmt(worst['yield_per_acre'])} kg ('{worst['variety']}') to "
                    f"{fmt(best['yield_per_acre'])} kg ('{best['variety']}'), a {pct(gap)} gap that is worth "
                    "investigating as a variety, block or management effect."
                )

    blocks: list[dict[str, Any]] = []
    block_chart: list[dict[str, Any]] = []
    if block_col:
        grouped = df.copy()
        grouped[production] = _numeric(grouped, production)
        agg_map = {production: "sum"}
        extra_col = saleable_col or production
        for col in (saleable_col, area_col, rejected_col):
            if col and col not in agg_map:
                grouped[col] = _numeric(grouped, col)
                agg_map[col] = "sum"
        summary = grouped.groupby(grouped[block_col].astype(str)).agg(agg_map).reset_index()
        mean_yield = None
        rows = []
        for _, row in summary.iterrows():
            a = float(row[area_col]) if area_col and area_col in summary.columns else None
            output = float(row[extra_col]) if extra_col in summary.columns else float(row[production])
            per_acre = None
            if a:
                per_acre = output / a
                per_acre = per_acre * ACRE_TO_HECTARE if area_is_hectare else per_acre
            rows.append(
                {
                    "block": str(row[block_col]),
                    "production_kg": float(row[production]),
                    "area": a,
                    "yield_per_acre": per_acre,
                    "rejection_rate": (
                        float(row[rejected_col]) / float(row[production])
                        if rejected_col and rejected_col in summary.columns and float(row[production])
                        else None
                    ),
                }
            )
        yields = [r["yield_per_acre"] for r in rows if r["yield_per_acre"]]
        if yields:
            mean_yield = float(np.mean(yields))
            for r in rows:
                r["vs_mean_pct"] = (r["yield_per_acre"] / mean_yield - 1) if r["yield_per_acre"] and mean_yield else None
        rows.sort(key=lambda r: -(r["yield_per_acre"] or 0))
        blocks = rows
        block_chart = [{"block": r["block"], "yield_per_acre": r["yield_per_acre"]} for r in rows[:12]]
        if yields and len(yields) >= 2:
            best = max(rows, key=lambda r: r["yield_per_acre"] or 0)
            worst = min(rows, key=lambda r: r["yield_per_acre"] or float("inf"))
            spread = safe_div((best["yield_per_acre"] or 0) - (worst["yield_per_acre"] or 0), worst["yield_per_acre"])
            asserts.append(
                f"Field/block performance varies: '{best['block']}' yields {fmt(best['yield_per_acre'])} kg/acre "
                f"versus {fmt(worst['yield_per_acre'])} kg/acre for '{worst['block']}' ({pct(spread)} spread). "
                "A consistent gap points to soil, irrigation, age or management differences rather than chance alone."
            )
            cv = float(np.std(yields, ddof=1) / np.mean(yields)) if len(yields) > 1 and np.mean(yields) else None
            if cv is not None:
                asserts.append(
                    f"Yield consistency across blocks: coefficient of variation {pct(cv)}, meaning "
                    f"{'high' if cv > 0.2 else 'moderate' if cv > 0.1 else 'low'} variability between blocks."
                )

    seasons: list[dict[str, Any]] = []
    season_chart: list[dict[str, Any]] = []
    if season_col:
        grouped = df.copy()
        grouped[production] = _numeric(grouped, production)
        agg_map = {production: "sum"}
        if area_col:
            grouped[area_col] = _numeric(grouped, area_col)
            agg_map[area_col] = "sum"
        if rejected_col:
            grouped[rejected_col] = _numeric(grouped, rejected_col)
            agg_map[rejected_col] = "sum"
        summary = grouped.groupby(grouped[season_col].astype(str)).agg(agg_map).reset_index()
        for _, row in summary.iterrows():
            a = float(row[area_col]) if area_col and area_col in summary.columns else None
            per_acre = None
            if a:
                per_acre = float(row[production]) / a
                per_acre = per_acre * ACRE_TO_HECTARE if area_is_hectare else per_acre
            seasons.append(
                {
                    "season": str(row[season_col]),
                    "production_kg": float(row[production]),
                    "area": a,
                    "yield_per_acre": per_acre,
                    "rejection_rate": (
                        float(row[rejected_col]) / float(row[production])
                        if rejected_col and rejected_col in summary.columns and float(row[production])
                        else None
                    ),
                }
            )
        seasons.sort(key=lambda s: s["season"])
        season_chart = [{"season": s["season"], "production_kg": s["production_kg"], "yield_per_acre": s["yield_per_acre"]} for s in seasons]
        if len(seasons) >= 2:
            first, last = seasons[0], seasons[-1]
            growth = safe_div(last["production_kg"] - first["production_kg"], first["production_kg"])
            values = [s["production_kg"] for s in seasons]
            variability = float(np.std(values, ddof=1) / np.mean(values)) if np.mean(values) else None
            asserts.append(
                f"Across {len(seasons)} periods, production moved from {fmt(first['production_kg'])} kg to "
                f"{fmt(last['production_kg'])} kg ({pct(growth)}), with production variability "
                f"(CV) of {pct(variability)}."
            )

    weighted_price = _weighted_price(df, price_col, quantity_col or saleable_col)
    revenue = _sum(_numeric(df, revenue_col)) if revenue_col else None
    cost = _sum(_numeric(df, cost_col)) if cost_col else None
    financial = {
        "weighted_price": weighted_price,
        "revenue": revenue,
        "cost": cost,
        "gross_margin": (revenue - cost) if revenue is not None and cost is not None else None,
        "margin_pct": safe_div(revenue - cost, revenue) if revenue is not None and cost is not None else None,
        "revenue_per_kg": safe_div(revenue, saleable) if revenue is not None and saleable else None,
        "revenue_per_acre": safe_div(revenue, area) if revenue is not None and area else None,
    }

    detected = {
        "production": production,
        "saleable": saleable_col,
        "rejected": rejected_col,
        "area": area_col,
        "variety": variety_col,
        "block": block_col,
        "season": season_col,
        "price": price_col,
        "revenue": revenue_col,
        "cost": cost_col,
        "trees": tree_col,
    }
    missing = [
        label
        for label, col in (
            ("area (yield per acre/hectare)", area_col),
            ("rejection/waste", rejected_col),
            ("variety or crop", variety_col),
            ("block/field", block_col),
            ("season or period", season_col),
        )
        if not col
    ]

    summary = (
        f"Production analysis on table '{table_name}': {fmt(total_production)} kg total"
        + (f", {fmt(saleable)} kg saleable" if saleable is not None else "")
        + (f", {pct(wastage_rate)} rejected" if wastage_rate is not None else "")
        + (f", {fmt(yield_per_acre)} kg/acre" if yield_per_acre is not None else "")
        + "."
    )
    return to_native(
        {
            "available": True,
            "table": table_name,
            "detected": detected,
            "kpis": kpis,
            "financial": financial,
            "varieties": varieties,
            "blocks": blocks,
            "seasons": seasons,
            "charts": {
                "production_by_variety": variety_chart,
                "yield_by_block": block_chart,
                "seasonal_production": season_chart,
            },
            "findings": asserts,
            "summary": summary,
            "missing_capabilities": missing,
            "notes": [
                "Yield per acre uses saleable output when a saleable column exists, otherwise total production.",
                "1 acre = 0.404686 hectares; conversions are shown explicitly.",
                "Rejection rate is rejected output divided by total production, not by saleable output.",
                "Comparisons between blocks or varieties are descriptive unless a formal test is run on the Statistics page.",
            ],
        }
    )
