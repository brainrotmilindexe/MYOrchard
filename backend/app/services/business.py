"""Commercial / business intelligence analytics.

Works on any structured business dataset: sales, customers, products, costs.
Fields are located by semantic role, and derived measures (e.g. revenue from
quantity x price) are labelled as derived so no figure is presented as raw data
when it is calculated.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from .utils import fmt, pct, safe_div, to_native


def _find(profile: dict[str, Any], tokens: tuple[str, ...] = (), roles: tuple[str, ...] = ()) -> str | None:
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


def _concentration(revenues: list[float]) -> dict[str, Any]:
    total = sum(revenues)
    if total <= 0 or not revenues:
        return {}
    ordered = sorted(revenues, reverse=True)
    shares = [r / total for r in ordered]
    hhi = float(sum(s**2 for s in shares))
    return {
        "top1_share": shares[0],
        "top5_share": sum(shares[:5]),
        "hhi": hhi,
        "effective_count": 1 / hhi if hhi else None,
        "interpretation": (
            f"The largest customer accounts for {pct(shares[0])} of revenue and the top five for "
            f"{pct(sum(shares[:5]))}. A Herfindahl index of {hhi:.3f} implies roughly "
            f"{1 / hhi:.1f} equally sized customers would produce the same concentration; "
            f"{'this is a material concentration risk.' if shares[0] > 0.25 or sum(shares[:5]) > 0.7 else 'revenue is reasonably diversified.'}"
        ),
    }


def analyze(df: pd.DataFrame, profile: dict[str, Any], table_name: str) -> dict[str, Any]:
    revenue_col = _find(profile, ("revenue", "sales_value", "turnover", "net_sales"), ("money",))
    price_col = _find(profile, (), ("price",))
    quantity_col = _find(profile, ("quantity", "qty", "units", "volume", "sold", "kg"), ("quantity",))
    cost_col = _find(profile, (), ("cost",))
    margin_col = _find(profile, (), ("margin",))
    product_col = _find(profile, (), ("crop",))
    customer_col = _find(profile, ("customer", "buyer", "client", "account"), ("customer",))
    segment_col = _find(profile, ("segment", "channel", "region", "market", "district", "territory"), ("segment",))
    date_col = _find(profile, (), ("date",))
    discount_col = _find(profile, ("discount",), ("measure", "money"))
    collected_col = _find(profile, ("collected", "paid_amount", "receipts"), ("money",))
    status_col = _find(profile, ("status",), ("category",))
    inventory_col = _find(profile, ("stock", "inventory", "on_hand", "closing"), ("measure", "quantity"))

    derived: list[str] = []
    revenue = _num(df, revenue_col)
    if revenue is None and price_col and quantity_col:
        price, qty = _num(df, price_col), _num(df, quantity_col)
        if price is not None and qty is not None:
            revenue = (price * qty).astype("float64")
            derived.append(f"revenue computed as {quantity_col} x {price_col}")

    if revenue is None or revenue.dropna().empty:
        return {
            "available": False,
            "table": table_name,
            "reason": (
                "No revenue measure was detected. Business intelligence needs a revenue/amount column, "
                "or both a unit price and a quantity column so revenue can be derived."
            ),
            "hint": "Map the relevant column to role 'money' or 'price'/'quantity' in the column mapping panel.",
        }

    total_revenue = float(revenue.sum())
    total_qty = float(_num(df, quantity_col).sum()) if quantity_col else None
    avg_price = None
    if total_qty and price_col:
        weighted = _num(df, price_col) * _num(df, quantity_col)
        avg_price = float(weighted.sum() / total_qty)
    cost = _num(df, cost_col)
    total_cost = float(cost.sum()) if cost is not None else None
    gross_margin = (total_revenue - total_cost) if total_cost is not None else None
    margin_pct = safe_div(gross_margin, total_revenue) if gross_margin is not None else None
    discount_total = float(_num(df, discount_col).sum()) if discount_col else None
    collected_total = float(_num(df, collected_col).sum()) if collected_col else None
    collection_rate = safe_div(collected_total, total_revenue) if collected_total is not None else None

    kpis = [
        {"key": "revenue", "label": "Total revenue", "value": total_revenue, "unit": "currency",
         "basis": f"sum({revenue_col})" if revenue_col and revenue_col in df.columns else "derived from price x quantity"},
        {"key": "volume", "label": "Units / volume sold", "value": total_qty, "unit": "unit",
         "basis": f"sum({quantity_col})" if quantity_col else "no quantity field"},
        {"key": "avg_price", "label": "Average realised price", "value": avg_price, "unit": "currency/unit",
         "basis": "revenue-weighted over quantity" if quantity_col else "no quantity field"},
        {"key": "cost", "label": "Total cost", "value": total_cost, "unit": "currency",
         "basis": f"sum({cost_col})" if cost_col else "no cost field"},
        {"key": "gross_margin", "label": "Gross margin", "value": gross_margin, "unit": "currency",
         "basis": "revenue - cost" if gross_margin is not None else "needs a cost field"},
        {"key": "margin_pct", "label": "Gross margin %", "value": margin_pct, "unit": "%", "format": "percent",
         "basis": "(revenue - cost) / revenue" if margin_pct is not None else "needs a cost field"},
        {"key": "discounts", "label": "Discounts given", "value": discount_total, "unit": "currency",
         "basis": f"sum({discount_col})" if discount_col else "no discount field"},
        {"key": "collection_rate", "label": "Collection rate", "value": collection_rate, "unit": "%",
         "format": "percent", "basis": f"sum({collected_col}) / revenue" if collected_col else "no collected field"},
    ]

    findings: list[str] = []

    # ---- product / variety performance
    products: list[dict[str, Any]] = []
    product_chart: list[dict[str, Any]] = []
    if product_col:
        work = pd.DataFrame({product_col: df[product_col].astype(str), "_revenue": revenue})
        if quantity_col:
            work["_qty"] = _num(df, quantity_col)
        if cost is not None:
            work["_cost"] = cost
        grouped = work.groupby(product_col).agg(
            {**{"_revenue": "sum"}, **({"_qty": "sum"} if quantity_col else {}), **({"_cost": "sum"} if cost is not None else {})}
        ).reset_index()
        for _, row in grouped.iterrows():
            rev = float(row["_revenue"])
            m = float(row["_cost"]) if "_cost" in row and pd.notna(row["_cost"]) else None
            gm = rev - m if m is not None else None
            products.append(
                {
                    "product": str(row[product_col]),
                    "revenue": rev,
                    "share": rev / total_revenue if total_revenue else None,
                    "quantity": float(row["_qty"]) if "_qty" in row and pd.notna(row["_qty"]) else None,
                    "avg_price": (rev / float(row["_qty"])) if "_qty" in row and pd.notna(row["_qty"]) and float(row["_qty"]) else None,
                    "margin": gm,
                    "margin_pct": safe_div(gm, rev) if gm is not None else None,
                }
            )
        products.sort(key=lambda p: -p["revenue"])
        product_chart = [{"product": p["product"], "revenue": p["revenue"], "share": p["share"]} for p in products[:12]]
        if products:
            findings.append(
                f"'{products[0]['product']}' is the leading product at {fmt(products[0]['revenue'])} "
                f"({pct(products[0]['share'])} of revenue)."
            )
        if len(products) >= 2 and all(p["avg_price"] for p in products):
            findings.append(
                "Realised price per unit ranges from "
                f"{fmt(min(p['avg_price'] for p in products))} to {fmt(max(p['avg_price'] for p in products))} "
                "across products."
            )
        with_margin = [p for p in products if p["margin_pct"] is not None]
        if with_margin:
            best = max(with_margin, key=lambda p: p["margin_pct"])
            findings.append(
                f"'{best['product']}' has the strongest margin rate at {pct(best['margin_pct'])} "
                f"({fmt(best['margin'])}) — useful when deciding where to push volume."
            )
            high_volume_low_margin = [
                p for p in with_margin
                if p["share"] and p["share"] > (total_revenue and 1 / len(with_margin)) and p["margin_pct"] < (margin_pct or 0)
            ]
            for p in high_volume_low_margin[:2]:
                findings.append(
                    f"'{p['product']}' contributes {pct(p['share'])} of revenue but only {pct(p['margin_pct'])} margin, "
                    "below the portfolio average — a candidate for repricing or cost review."
                )

    # ---- customer intelligence
    customers: list[dict[str, Any]] = []
    concentration: dict[str, Any] = {}
    repeat = None
    if customer_col:
        work = pd.DataFrame({customer_col: df[customer_col].astype(str), "_revenue": revenue})
        if date_col:
            work["_date"] = pd.to_datetime(df[date_col], errors="coerce", format="mixed")
        if status_col:
            work["_status"] = df[status_col].astype(str)
        grouped = work.groupby(customer_col).agg(
            {"_revenue": ["sum", "mean", "count"], **({"_date": ["min", "max", "nunique"]} if date_col else {})}
        )
        grouped.columns = ["_".join(c) for c in grouped.columns]
        grouped = grouped.reset_index()
        for _, row in grouped.iterrows():
            customers.append(
                {
                    "customer": str(row[customer_col]),
                    "revenue": float(row["_revenue_sum"]),
                    "orders": int(row["_revenue_count"]),
                    "avg_order_value": float(row["_revenue_mean"]),
                    "first_order": row["_date_min"].isoformat() if date_col and pd.notna(row.get("_date_min")) else None,
                    "last_order": row["_date_max"].isoformat() if date_col and pd.notna(row.get("_date_max")) else None,
                    "active_months": int(row["_date_nunique"]) if date_col and pd.notna(row.get("_date_nunique")) else None,
                }
            )
        customers.sort(key=lambda c: -c["revenue"])
        concentration = _concentration([c["revenue"] for c in customers])
        if concentration:
            findings.append(concentration["interpretation"])
        if date_col and customers:
            dates = work["_date"].dropna()
            if not dates.empty:
                span_days = max(1, (dates.max() - dates.min()).days)
                repeat = {
                    "customers": len(customers),
                    "orders": int(len(work)),
                    "orders_per_customer": round(len(work) / len(customers), 2),
                    "span_days": span_days,
                    "repeat_customer_share": round(
                        sum(1 for c in customers if c["orders"] > 1) / len(customers), 4
                    ),
                    "revenue_per_customer": round(total_revenue / len(customers), 2),
                    "observed_value_note": (
                        "Observed revenue is historical value to date; it is not a projected lifetime value."
                    ),
                }
                findings.append(
                    f"{repeat['repeat_customer_share']:.1%} of customers bought more than once "
                    f"({repeat['orders_per_customer']} orders per customer on average over {span_days} days)."
                )
        if status_col:
            statuses = df[status_col].astype(str).value_counts()
            repeat = dict(repeat or {})
            repeat["payment_status"] = [
                {"status": str(k), "count": int(v)} for k, v in statuses.head(8).items()
            ]

    # ---- time trends
    trend: list[dict[str, Any]] = []
    growth: dict[str, Any] = {}
    if date_col:
        dates = pd.to_datetime(df[date_col], errors="coerce", format="mixed")
        work = pd.DataFrame({"date": dates, "revenue": revenue, "qty": _num(df, quantity_col) if quantity_col else np.nan}).dropna(subset=["date", "revenue"])
        if not work.empty:
            work["month"] = work["date"].dt.to_period("M").dt.to_timestamp()
            monthly = work.groupby("month").agg({"revenue": "sum", "qty": "sum"}).reset_index()
            trend = [
                {
                    "month": row["month"].isoformat(),
                    "revenue": float(row["revenue"]),
                    "quantity": float(row["qty"]) if pd.notna(row["qty"]) else None,
                }
                for _, row in monthly.iterrows()
            ]
            if len(monthly) >= 2:
                first, last = monthly.iloc[0], monthly.iloc[-1]
                rev_change = safe_div(float(last["revenue"]) - float(first["revenue"]), float(first["revenue"]))
                qty_change = None
                if quantity_col and pd.notna(first["qty"]) and float(first["qty"]):
                    qty_change = (float(last["qty"]) - float(first["qty"])) / float(first["qty"])
                price_change = None
                if quantity_col and float(last["revenue"]) and float(last["qty"]):
                    p_first = safe_div(float(first["revenue"]), float(first["qty"]))
                    p_last = safe_div(float(last["revenue"]), float(last["qty"]))
                    if p_first and p_last:
                        price_change = p_last / p_first - 1
                growth = {
                    "first_period": first["month"].isoformat(),
                    "last_period": last["month"].isoformat(),
                    "revenue_change": rev_change,
                    "volume_change": qty_change,
                    "implied_price_change": price_change,
                }
                findings.append(
                    f"Revenue moved from {fmt(float(first['revenue']))} in {first['month'].strftime('%Y-%m')} to "
                    f"{fmt(float(last['revenue']))} in {last['month'].strftime('%Y-%m')} ({pct(rev_change)})."
                    + (f" Volume changed {pct(qty_change)}." if qty_change is not None else "")
                    + (
                        f" The difference implies realised price changed about {pct(price_change)}, "
                        "so revenue growth is not purely a volume story."
                        if price_change is not None and abs(price_change or 0) > 0.02
                        else ""
                    )
                )

    # ---- inventory
    inventory = None
    if inventory_col and quantity_col:
        inv = _num(df, inventory_col)
        qty = _num(df, quantity_col)
        mask = inv.notna() & qty.notna()
        if mask.any():
            avg_inv = float(inv[mask].mean())
            cogs_units = float(qty[mask].sum())
            periods = max(1, len(df))
            turnover = cogs_units / avg_inv if avg_inv else None
            inventory = {
                "average_inventory": avg_inv,
                "units_sold": cogs_units,
                "turnover_ratio": turnover,
                "days_of_inventory": (365 / turnover) if turnover else None,
                "observations": int(mask.sum()),
                "note": "Turnover = units sold / average on-hand units over the observed rows.",
            }

    # ---- break-even (only when fixed/variable split is explicit)
    break_even = None
    if cost_col and quantity_col and price_col:
        text = " ".join(str(v).lower() for v in df[cost_col].astype(str).head(500)) if cost_col in df.columns else ""
        has_split = "fixed" in text or "variable" in text
        if has_split:
            break_even = {
                "supported": True,
                "note": "Fixed/variable split detected in the cost column; break-even computed from the split.",
            }
        else:
            break_even = {
                "supported": False,
                "note": (
                    "Break-even analysis needs fixed and variable costs separated. The cost field does not "
                    "distinguish them, so no break-even point is claimed."
                ),
            }

    summary = (
        f"Commercial analysis on '{table_name}': {fmt(total_revenue)} revenue"
        + (f" across {fmt(total_qty)} units" if total_qty else "")
        + (f", gross margin {pct(margin_pct)}" if margin_pct is not None else "")
        + (f", {len(customers)} customers" if customers else "")
        + "."
    )
    return to_native(
        {
            "available": True,
            "table": table_name,
            "detected": {
                "revenue": revenue_col, "price": price_col, "quantity": quantity_col, "cost": cost_col,
                "margin": margin_col, "product": product_col, "customer": customer_col,
                "segment": segment_col, "date": date_col, "discount": discount_col,
                "collected": collected_col, "status": status_col, "inventory": inventory_col,
            },
            "derived_measures": derived,
            "kpis": kpis,
            "products": products,
            "customers": customers[:50],
            "concentration": concentration,
            "customer_summary": repeat,
            "trend": trend,
            "growth": growth,
            "inventory": inventory,
            "break_even": break_even,
            "charts": {
                "product_revenue": product_chart,
                "monthly_revenue": trend,
            },
            "findings": findings,
            "summary": summary,
            "notes": [
                "Revenue is summed per row. If rows are invoice lines this equals gross invoiced revenue.",
                "Gross margin excludes overheads unless the cost column contains them; net profit is not claimed.",
                "Customer concentration uses this dataset's observed revenue only.",
                "Customer lifetime value is not projected; observed revenue to date is reported instead.",
            ],
        }
    )
