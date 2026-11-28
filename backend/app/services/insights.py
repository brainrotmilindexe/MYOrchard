"""Analytical discovery engine.

Rule-based candidate generation over *computed* results. Each insight carries
the analytical question, the variables used, the method, the supporting
numbers, a chart payload, an interpretation and its limitations. Insights are
ranked by a documented score (magnitude of effect x data sufficiency x
business relevance), and trivial findings are filtered out.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from . import agri, business, eda
from .utils import fmt, pct, safe_div, to_native


def _score(magnitude: float, sufficiency: float, relevance: float) -> float:
    """0-100 ranking score. All three inputs are in [0, 1]."""
    return round(100 * (0.5 * min(1.0, magnitude) + 0.25 * min(1.0, sufficiency) + 0.25 * min(1.0, relevance)), 1)


def discover(tables: list[dict[str, Any]]) -> dict[str, Any]:
    """Run discovery across every table in the dataset.

    ``tables`` items: {"name", "df", "profile", "quality"}
    """
    insights: list[dict[str, Any]] = []
    coverage_notes: list[str] = []

    for item in tables:
        name, df, profile = item["name"], item["df"], item["profile"]
        n = max(1, len(df))

        # ---------- 1. concentration and product mix (business)
        biz = business.analyze(df, profile, name)
        if biz.get("available"):
            for product in biz.get("products", [])[:1]:
                share = product.get("share") or 0
                insights.append(
                    {
                        "id": f"{name}-product-lead",
                        "question": "Which product carries the most revenue, and how concentrated is the mix?",
                        "category": "commercial",
                        "table": name,
                        "variables": [biz["detected"].get("product"), biz["detected"].get("revenue")],
                        "method": "Summed revenue by product; share of total revenue.",
                        "result": {
                            "product": product["product"],
                            "revenue": product["revenue"],
                            "share": share,
                            "products_analysed": len(biz["products"]),
                        },
                        "chart": {"type": "bar", "data": biz["charts"]["product_revenue"], "x": "product", "y": "revenue"},
                        "interpretation": (
                            f"'{product['product']}' generates {pct(share)} of revenue "
                            f"({fmt(product['revenue'])}). "
                            + (
                                "The mix is concentrated, so a price or supply shock in this line would move total revenue materially."
                                if share > 0.4
                                else "The mix is reasonably balanced across products."
                            )
                        ),
                        "confidence": "high" if n > 50 else "medium",
                        "limitations": ["Revenue share ignores margin unless a cost field is present."],
                        "score": _score(share * 2, min(n / 200, 1), 0.9),
                    }
                )
                break

            conc = biz.get("concentration") or {}
            if conc:
                top1 = conc.get("top1_share") or 0
                insights.append(
                    {
                        "id": f"{name}-customer-concentration",
                        "question": "How exposed is revenue to a small number of customers?",
                        "category": "customer",
                        "table": name,
                        "variables": [biz["detected"].get("customer"), biz["detected"].get("revenue")],
                        "method": "Revenue per customer; top-1/top-5 share and Herfindahl index.",
                        "result": {
                            "top1_share": top1,
                            "top5_share": conc.get("top5_share"),
                            "hhi": conc.get("hhi"),
                            "effective_customers": conc.get("effective_count"),
                        },
                        "chart": {
                            "type": "bar",
                            "data": [
                                {"customer": c["customer"], "revenue": c["revenue"]}
                                for c in biz.get("customers", [])[:10]
                            ],
                            "x": "customer",
                            "y": "revenue",
                        },
                        "interpretation": conc.get("interpretation", ""),
                        "confidence": "high",
                        "limitations": [
                            "Uses observed revenue only; contractual or future volume is not considered.",
                        ],
                        "score": _score(top1 * 3, min(n / 200, 1), 0.95),
                    }
                )

            low_margin = [
                p for p in biz.get("products", [])
                if p.get("margin_pct") is not None and biz.get("kpis")
                and p.get("margin_pct") < (next((k["value"] for k in biz["kpis"] if k["key"] == "margin_pct"), 0) or 0)
                and (p.get("share") or 0) > 0.15
            ]
            if low_margin:
                p = low_margin[0]
                portfolio = next((k["value"] for k in biz["kpis"] if k["key"] == "margin_pct"), None)
                insights.append(
                    {
                        "id": f"{name}-volume-margin-gap",
                        "question": "Which high-volume lines earn a below-average margin?",
                        "category": "profitability",
                        "table": name,
                        "variables": [biz["detected"].get("product"), biz["detected"].get("revenue"), biz["detected"].get("cost")],
                        "method": "Product margin rate compared with the portfolio margin rate.",
                        "result": {
                            "product": p["product"],
                            "product_margin_pct": p["margin_pct"],
                            "portfolio_margin_pct": portfolio,
                            "revenue_share": p["share"],
                        },
                        "chart": {
                            "type": "bar",
                            "data": [
                                {"product": x["product"], "margin_pct": x.get("margin_pct")}
                                for x in biz.get("products", [])[:10] if x.get("margin_pct") is not None
                            ],
                            "x": "product",
                            "y": "margin_pct",
                        },
                        "interpretation": (
                            f"'{p['product']}' accounts for {pct(p['share'])} of revenue but earns "
                            f"{pct(p['margin_pct'])} margin against a portfolio rate of {pct(portfolio)}. "
                            "Repricing, renegotiating inputs or shifting mix would have a leveraged effect on profit."
                        ),
                        "confidence": "medium",
                        "limitations": ["Margin depends on the completeness of the cost field."],
                        "score": _score(abs((portfolio or 0) - p["margin_pct"]) * 3, min(n / 200, 1), 0.85),
                    }
                )

            growth = biz.get("growth") or {}
            if growth.get("revenue_change") is not None:
                rev = growth["revenue_change"]
                vol = growth.get("volume_change")
                insights.append(
                    {
                        "id": f"{name}-growth-decomposition",
                        "question": "Is revenue growth driven by volume or by price?",
                        "category": "commercial",
                        "table": name,
                        "variables": [biz["detected"].get("date"), biz["detected"].get("revenue"), biz["detected"].get("quantity")],
                        "method": "First vs last monthly period: revenue change, volume change and implied price change.",
                        "result": growth,
                        "chart": {"type": "line", "data": biz.get("trend", []), "x": "month", "y": "revenue"},
                        "interpretation": (
                            f"Revenue changed {pct(rev)} between {growth.get('first_period', '')[:7]} and "
                            f"{growth.get('last_period', '')[:7]}"
                            + (f" while volume changed {pct(vol)}" if vol is not None else "")
                            + (
                                f", implying realised price moved about {pct(growth.get('implied_price_change'))}."
                                if growth.get("implied_price_change") is not None
                                else "."
                            )
                            + (
                                " Growth is therefore price-led, which is harder to sustain as volume falls."
                                if vol is not None and rev > 0 and vol < 0
                                else " Volume and price moved in the same direction, reinforcing the revenue change."
                                if vol is not None and rev * (vol or 0) > 0
                                else ""
                            )
                        ),
                        "confidence": "medium",
                        "limitations": [
                            "Compares the first and last period only; intermediate volatility is not shown.",
                            "If discounts are included in revenue, the implied price includes discount effects.",
                        ],
                        "score": _score(abs(rev) * 2, min(len(biz.get("trend", [])) / 12, 1), 0.9),
                    }
                )

            if biz.get("kpis"):
                collection = next((k["value"] for k in biz["kpis"] if k["key"] == "collection_rate"), None)
                if collection is not None and collection < 0.98:
                    insights.append(
                        {
                            "id": f"{name}-collection-gap",
                            "question": "How much invoiced revenue remains uncollected?",
                            "category": "financial risk",
                            "table": name,
                            "variables": [biz["detected"].get("revenue"), biz["detected"].get("collected")],
                            "method": "Collected amount / invoiced revenue.",
                            "result": {"collection_rate": collection, "uncollected": 1 - collection},
                            "chart": None,
                            "interpretation": (
                                f"{pct(1 - collection)} of invoiced revenue is not yet collected. "
                                "This is a working-capital issue: profitability can look healthy while cash is tied up."
                            ),
                            "confidence": "high",
                            "limitations": ["Does not distinguish overdue from recently invoiced amounts without due dates."],
                            "score": _score((1 - collection) * 4, 1, 0.8),
                        }
                    )

        # ---------- 2. agricultural findings
        ag = agri.analyze(df, profile, name)
        if ag.get("available"):
            for kpi in ag.get("kpis", []):
                if kpi["key"] == "wastage_rate" and kpi.get("value"):
                    rate = kpi["value"]
                    insights.append(
                        {
                            "id": f"{name}-rejection",
                            "question": "How much harvested output is lost before sale?",
                            "category": "agriculture",
                            "table": name,
                            "variables": [ag["detected"].get("production"), ag["detected"].get("rejected")],
                            "method": "Rejected output / total production.",
                            "result": {"rejection_rate": rate},
                            "chart": None,
                            "interpretation": (
                                f"{pct(rate)} of harvested output is rejected. "
                                + (
                                    "At this level the loss is a commercial problem, not just an operational detail: "
                                    "grading, harvest timing or post-harvest handling deserve review."
                                    if rate > 0.1
                                    else "This is within the range where marginal improvements still pay off."
                                )
                            ),
                            "confidence": "high",
                            "limitations": ["Rejection definitions vary; confirm what counts as rejected."],
                            "score": _score(rate * 4, min(n / 200, 1), 0.9),
                        }
                    )
            blocks = [b for b in ag.get("blocks", []) if b.get("yield_per_acre")]
            if len(blocks) >= 2:
                best, worst = blocks[0], blocks[-1]
                gap = safe_div(best["yield_per_acre"] - worst["yield_per_acre"], worst["yield_per_acre"])
                insights.append(
                    {
                        "id": f"{name}-block-gap",
                        "question": "Which blocks underperform on yield, and by how much?",
                        "category": "agriculture",
                        "table": name,
                        "variables": [ag["detected"].get("block"), ag["detected"].get("production"), ag["detected"].get("area")],
                        "method": "Output per unit area by block, compared with the block average.",
                        "result": {
                            "best_block": best["block"], "best_yield": best["yield_per_acre"],
                            "worst_block": worst["block"], "worst_yield": worst["yield_per_acre"],
                            "gap_pct": gap,
                        },
                        "chart": {"type": "bar", "data": ag["charts"]["yield_by_block"], "x": "block", "y": "yield_per_acre"},
                        "interpretation": (
                            f"'{best['block']}' yields {fmt(best['yield_per_acre'])} per acre against "
                            f"{fmt(worst['yield_per_acre'])} for '{worst['block']}' ({pct(gap)} difference). "
                            "Bringing the weakest block to the median would raise total output without extra land."
                        ),
                        "confidence": "medium",
                        "limitations": [
                            "Block differences are descriptive; variety mix and block age may explain the gap.",
                            "Area allocation per row affects the denominator; verify area fields are accurate.",
                        ],
                        "score": _score((gap or 0) * 1.5, 1 if len(blocks) >= 3 else 0.6, 0.95),
                    }
                )

            seasons = [s for s in ag.get("seasons", []) if s.get("production_kg")]
            if len(seasons) >= 3:
                values = [s["production_kg"] for s in seasons]
                cv = float(np.std(values, ddof=1) / np.mean(values)) if np.mean(values) else 0
                insights.append(
                    {
                        "id": f"{name}-variability",
                        "question": "How consistent is production between seasons?",
                        "category": "agriculture",
                        "table": name,
                        "variables": [ag["detected"].get("season"), ag["detected"].get("production")],
                        "method": "Coefficient of variation of seasonal production.",
                        "result": {"seasonal_cv": cv, "periods": len(seasons), "best": max(seasons, key=lambda s: s["production_kg"])["season"],
                                   "worst": min(seasons, key=lambda s: s["production_kg"])["season"]},
                        "chart": {"type": "line", "data": ag["charts"]["seasonal_production"], "x": "season", "y": "production_kg"},
                        "interpretation": (
                            f"Seasonal production varies with a coefficient of variation of {pct(cv)}. "
                            + (
                                "That is high enough to complicate planning, pricing and labour scheduling."
                                if cv > 0.2
                                else "Variability is moderate and management is comparatively predictable."
                            )
                        ),
                        "confidence": "medium",
                        "limitations": ["A short history makes the variability estimate itself uncertain."],
                        "score": _score(cv * 3, min(len(seasons) / 8, 1), 0.8),
                    }
                )

        # ---------- 3. statistical associations
        numeric = [c["name"] for c in profile["columns"] if "numeric" in c and c.get("distinct", 0) > 2]
        if len(numeric) >= 2:
            try:
                cm = eda.correlation_matrix(df, numeric[:14])
                for pair in cm["top_pairs"][:2]:
                    if pair["abs_r"] < 0.45:
                        continue
                    insights.append(
                        {
                            "id": f"{name}-corr-{pair['a']}-{pair['b']}",
                            "question": f"Is '{pair['b']}' associated with '{pair['a']}'?",
                            "category": "association",
                            "table": name,
                            "variables": [pair["a"], pair["b"]],
                            "method": f"{cm['method'].title()} correlation across complete pairs.",
                            "result": {"r": pair["r"], "strength": pair["strength"], "r_squared": pair["r"] ** 2},
                            "chart": None,
                            "interpretation": (
                                f"'{pair['a']}' and '{pair['b']}' share a {pair['strength']} "
                                f"{'positive' if pair['r'] > 0 else 'negative'} association "
                                f"(r = {pair['r']:.2f}), so they move together in this data. "
                                f"About {pair['r'] ** 2:.0%} of the variation is shared; the rest is unexplained, "
                                "and association alone does not prove that one causes the other."
                            ),
                            "confidence": "medium",
                            "limitations": [
                                "Correlation can be produced by a third, unmeasured variable.",
                                "Check the scatter plot for non-linearity before acting on the coefficient.",
                            ],
                            "score": _score(abs(pair["r"]) * 1.3, min(n / 300, 1), 0.7),
                        }
                    )
            except ValueError:
                pass

        # ---------- 4. data-quality risks (relevant to analytical trust)
        quality = item.get("quality") or {}
        for issue in (quality.get("issues") or [])[:2]:
            if issue["severity"] != "high":
                continue
            insights.append(
                {
                    "id": f"{name}-quality-{abs(hash(issue['message'])) % 100000}",
                    "question": "Could data quality undermine conclusions from this table?",
                    "category": "data quality",
                    "table": name,
                    "variables": [issue.get("column")],
                    "method": "Data-quality rule evaluation.",
                    "result": {"issue": issue["message"], "severity": issue["severity"]},
                    "chart": None,
                    "interpretation": (
                        f"{issue['message']} This affects {name} and should be resolved, or at least "
                        "reported, before the affected metrics are used for decisions."
                    ),
                    "confidence": "high",
                    "limitations": ["Quality rules are heuristics; a flagged value may still be legitimate."],
                    "score": _score(0.5, 1, 0.6),
                }
            )

        if not numeric and not ag.get("available") and not biz.get("available"):
            coverage_notes.append(
                f"Table '{name}' exposes no numeric or monetary measures, so only profiling and "
                "quality analysis apply to it."
            )

    # de-duplicate and rank
    seen: set[str] = set()
    unique: list[dict[str, Any]] = []
    for item in sorted(insights, key=lambda i: -i["score"]):
        if item["id"] in seen:
            continue
        seen.add(item["id"])
        unique.append(item)

    by_category: dict[str, int] = {}
    for item in unique:
        by_category[item["category"]] = by_category.get(item["category"], 0) + 1

    return to_native(
        {
            "generated": len(unique),
            "by_category": by_category,
            "insights": unique[:24],
            "coverage_notes": coverage_notes,
            "methodology": (
                "Candidate questions are generated from detected variable roles and computed statistics. "
                "Each candidate is scored as 0.5 x magnitude + 0.25 x data sufficiency + 0.25 x business "
                "relevance, all normalised to [0, 1], and candidates below the materiality thresholds "
                "(e.g. |r| < 0.45, non-high-severity quality flags) are dropped."
            ),
            "limitations": [
                "Discovery is rule-based and deterministic; it cannot propose questions outside its rule set.",
                "Insights describe association and descriptive statistics, not causal effects.",
                "Every number shown is computed from the current cleaned data; re-run after cleaning to refresh.",
            ],
        }
    )
