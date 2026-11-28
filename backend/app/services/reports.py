"""Report generation: CSV, Excel and PDF.

All figures are recomputed from the current cleaned data at export time; a
report never embeds a cached or invented number. PDF charts are simple bar
charts drawn with reportlab's own graphics layer (no extra dependencies).
"""

from __future__ import annotations

import io
from datetime import datetime, timezone
from typing import Any

import pandas as pd
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from ..core.config import settings
from .utils import fmt, pct

NAVY = colors.HexColor("#1B3A2F")
ACCENT = colors.HexColor("#3E7C59")
MUTED = colors.HexColor("#6B7A72")
LIGHT = colors.HexColor("#EEF3EF")


class ReportError(ValueError):
    pass


def _styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="MOTitle", parent=styles["Title"], fontName="Helvetica-Bold",
                              fontSize=22, leading=26, textColor=NAVY, alignment=TA_LEFT, spaceAfter=6))
    styles.add(ParagraphStyle(name="MOH1", parent=styles["Heading1"], fontName="Helvetica-Bold",
                              fontSize=14, leading=18, textColor=NAVY, spaceBefore=12, spaceAfter=6))
    styles.add(ParagraphStyle(name="MOH2", parent=styles["Heading2"], fontName="Helvetica-Bold",
                              fontSize=11, leading=14, textColor=ACCENT, spaceBefore=8, spaceAfter=3))
    styles.add(ParagraphStyle(name="MOBody", parent=styles["BodyText"], fontName="Helvetica",
                              fontSize=9.5, leading=13.5, textColor=colors.HexColor("#25312B"), spaceAfter=5))
    styles.add(ParagraphStyle(name="MOSmall", parent=styles["BodyText"], fontName="Helvetica",
                              fontSize=8, leading=10.5, textColor=MUTED, spaceAfter=3))
    return styles


def _table(rows: list[list[Any]], header: list[str], widths: list[float] | None = None) -> Table:
    data = [header] + rows
    table = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD6CF")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return table


def _bar_chart(labels: list[str], values: list[float], title: str, width: float = 380, height: float = 150) -> Drawing:
    drawing = Drawing(width, height)
    chart = VerticalBarChart()
    chart.x = 30
    chart.y = 30
    chart.height = height - 55
    chart.width = width - 60
    clean = [v if v is not None and v == v else 0 for v in values][:12]
    clean_labels = [str(lbl)[:14] for lbl in labels][:12]
    chart.data = [clean]
    chart.categoryAxis.categoryNames = clean_labels
    chart.categoryAxis.labels.fontSize = 6
    chart.categoryAxis.labels.angle = 25
    chart.valueAxis.labels.fontSize = 6
    chart.bars[0].fillColor = ACCENT
    chart.barWidth = 12
    chart.valueAxis.valueMin = min(0, min(clean) if clean else 0)
    drawing.add(chart)
    return drawing


def _quality_section(story, styles, tables: list[dict[str, Any]]) -> None:
    story.append(Paragraph("Data quality", styles["MOH1"]))
    for table in tables:
        q = table.get("quality") or {}
        if not q:
            continue
        story.append(Paragraph(f"Table: {table['name']}", styles["MOH2"]))
        story.append(
            Paragraph(
                f"Score <b>{q.get('score')}</b>/100 (grade {q.get('grade')}, {q.get('label')}). "
                "Formula: 100 x (0.30 completeness + 0.20 validity + 0.15 uniqueness + "
                "0.15 consistency + 0.10 coverage + 0.10 integrity).",
                styles["MOBody"],
            )
        )
        comps = q.get("components", {})
        story.append(
            _table(
                [[k, f"{v:.3f}"] for k, v in comps.items()],
                ["Component", "Score (0-1)"],
                [90 * mm, 40 * mm],
            )
        )
        issues = (q.get("issues") or [])[:8]
        if issues:
            story.append(Spacer(1, 4))
            story.append(
                _table(
                    [[i["severity"], i["category"], str(i.get("column") or "-"), i["message"]] for i in issues],
                    ["Severity", "Category", "Column", "Issue"],
                    [18 * mm, 25 * mm, 30 * mm, 90 * mm],
                )
            )
        story.append(Spacer(1, 6))


def _kpi_table(rows: list[dict[str, Any]]) -> Table:
    data = []
    for row in rows:
        if row.get("value") is None:
            continue
        value = row["value"]
        if row.get("format") == "percent":
            shown = pct(value)
        elif isinstance(value, (int, float)):
            shown = fmt(float(value))
        else:
            shown = str(value)
        data.append([row.get("label", ""), shown, row.get("unit") or "", row.get("basis", "")])
    return _table(data, ["Metric", "Value", "Unit", "Calculation"], [55 * mm, 28 * mm, 30 * mm, 62 * mm])


def _analyse(bundle: dict[str, Any]) -> dict[str, Any]:
    """Recompute the analyses the report needs from current data."""
    from . import agri, business, eda, insights

    table_frames = bundle["frames"]
    results: dict[str, Any] = {"tables": [], "agri": None, "business": None, "eda": None}
    for table in bundle["tables"]:
        name = table.name
        df = table_frames[name]
        profile = table.profile or {}
        entry = {"name": name, "table": table, "profile": profile, "quality": table.quality}
        results["tables"].append(entry)
    # Choose the richest tables for domain modules.
    for entry in results["tables"]:
        df = table_frames[entry["name"]]
        if results["agri"] is None:
            candidate = agri.analyze(df, entry["profile"], entry["name"])
            if candidate.get("available"):
                results["agri"] = candidate
        if results["business"] is None:
            candidate = business.analyze(df, entry["profile"], entry["name"])
            if candidate.get("available"):
                results["business"] = candidate
    first = results["tables"][0] if results["tables"] else None
    if first:
        results["eda"] = eda.overview(table_frames[first["name"]], first["profile"])
    results["insights"] = insights.discover(
        [
            {"name": e["name"], "df": table_frames[e["name"]], "profile": e["profile"], "quality": e["quality"]}
            for e in results["tables"]
        ]
    )
    return results


def build_pdf(bundle: dict[str, Any], kind: str) -> bytes:
    styles = _styles()
    dataset = bundle["dataset"]
    analysis = bundle["analysis"]
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=18 * mm, bottomMargin=16 * mm,
        title=f"MYOrchard {kind} report", author="MYOrchard",
    )
    story: list[Any] = []
    story.append(Paragraph(f"MYOrchard — {kind.replace('_', ' ').title()} report", styles["MOTitle"]))
    story.append(
        Paragraph(
            f"Dataset: <b>{dataset.name}</b> &nbsp;|&nbsp; Generated {datetime.now(timezone.utc).strftime('%d %B %Y, %H:%M UTC')} "
            f"&nbsp;|&nbsp; Source: {'synthetic demonstration data' if dataset.source == 'demo' else 'user upload'}",
            styles["MOBody"],
        )
    )
    if dataset.source == "demo":
        story.append(
            Paragraph(
                "All values in this report come from the synthetic MYOrchard mango demonstration dataset. "
                "They illustrate the analytics engine and are not real agricultural observations.",
                styles["MOSmall"],
            )
        )
    story.append(Spacer(1, 8))

    totals = {
        "tables": len(analysis["tables"]),
        "rows": sum(e["table"].n_rows for e in analysis["tables"]),
        "columns": sum(e["table"].n_columns for e in analysis["tables"]),
    }
    story.append(
        _table(
            [[str(totals["tables"]), f"{totals['rows']:,}", f"{totals['columns']:,}"]],
            ["Tables", "Rows", "Columns"],
            [30 * mm, 30 * mm, 30 * mm],
        )
    )
    story.append(Spacer(1, 8))

    if kind in {"executive", "insights", "data_quality", "agriculture", "business", "eda"}:
        story.append(Paragraph("Key findings", styles["MOH1"]))
        findings: list[str] = []
        if analysis.get("business"):
            findings.extend(analysis["business"].get("findings", [])[:5])
        if analysis.get("agri"):
            findings.extend(analysis["agri"].get("findings", [])[:5])
        for insight in analysis["insights"].get("insights", [])[:5]:
            findings.append(insight["interpretation"])
        if not findings:
            findings.append("No material findings were produced from this dataset.")
        for finding in findings[:10]:
            story.append(Paragraph(f"• {finding}", styles["MOBody"]))

    if analysis.get("business") and kind in {"executive", "business"}:
        story.append(Paragraph("Commercial performance", styles["MOH1"]))
        story.append(_kpi_table(analysis["business"]["kpis"]))
        products = analysis["business"].get("products", [])[:10]
        if products:
            story.append(Spacer(1, 6))
            story.append(Paragraph("Revenue by product", styles["MOH2"]))
            story.append(
                _bar_chart([p["product"] for p in products], [p["revenue"] for p in products], "Revenue by product")
            )
            story.append(
                _table(
                    [
                        [
                            p["product"],
                            fmt(p["revenue"]),
                            pct(p["share"]),
                            fmt(p.get("avg_price")),
                            pct(p.get("margin_pct")) if p.get("margin_pct") is not None else "n/a",
                        ]
                        for p in products
                    ],
                    ["Product", "Revenue", "Share", "Avg price", "Margin %"],
                    [45 * mm, 30 * mm, 25 * mm, 30 * mm, 25 * mm],
                )
            )
        concentration = analysis["business"].get("concentration") or {}
        if concentration:
            story.append(Paragraph("Customer concentration", styles["MOH2"]))
            story.append(
                _table(
                    [
                        [
                            pct(concentration.get("top1_share")),
                            pct(concentration.get("top5_share")),
                            f"{concentration.get('hhi', 0):.3f}",
                            fmt(concentration.get("effective_count")),
                        ]
                    ],
                    ["Top-1 share", "Top-5 share", "HHI", "Effective customers"],
                    [32 * mm, 32 * mm, 30 * mm, 40 * mm],
                )
            )
            story.append(Paragraph(concentration.get("interpretation", ""), styles["MOBody"]))

    if analysis.get("agri") and kind in {"executive", "agriculture"}:
        story.append(Paragraph("Agricultural performance", styles["MOH1"]))
        story.append(_kpi_table(analysis["agri"]["kpis"]))
        blocks = analysis["agri"].get("blocks", [])[:10]
        if blocks and any(b.get("yield_per_acre") for b in blocks):
            story.append(Spacer(1, 6))
            story.append(Paragraph("Yield per acre by block", styles["MOH2"]))
            story.append(
                _bar_chart(
                    [b["block"] for b in blocks],
                    [b.get("yield_per_acre") or 0 for b in blocks],
                    "Yield per acre by block",
                )
            )
            story.append(
                _table(
                    [
                        [
                            b["block"],
                            fmt(b.get("production_kg")),
                            fmt(b.get("area")),
                            fmt(b.get("yield_per_acre")),
                            pct(b.get("rejection_rate")) if b.get("rejection_rate") is not None else "n/a",
                        ]
                        for b in blocks
                    ],
                    ["Block", "Production", "Area", "Yield/acre", "Rejection"],
                    [35 * mm, 32 * mm, 25 * mm, 30 * mm, 28 * mm],
                )
            )
        varieties = analysis["agri"].get("varieties", [])[:10]
        if varieties:
            story.append(Paragraph("Variety mix", styles["MOH2"]))
            story.append(
                _table(
                    [
                        [
                            v["variety"],
                            fmt(v["production_kg"]),
                            pct(v["share"]),
                            fmt(v.get("yield_per_acre")),
                            pct(v.get("rejection_rate")) if v.get("rejection_rate") is not None else "n/a",
                        ]
                        for v in varieties
                    ],
                    ["Variety", "Production (kg)", "Share", "Yield/acre", "Rejection"],
                    [40 * mm, 35 * mm, 25 * mm, 28 * mm, 28 * mm],
                )
            )
        story.append(Paragraph("Capabilities not available", styles["MOH2"]))
        missing = analysis["agri"].get("missing_capabilities") or []
        story.append(
            Paragraph(
                ("; ".join(missing) + ". These metrics were omitted rather than estimated.") if missing
                else "All standard agricultural metrics were computable from this table.",
                styles["MOBody"],
            )
        )

    if kind in {"executive", "data_quality", "eda"}:
        _quality_section(story, styles, analysis["tables"])

    if analysis.get("eda") and kind in {"executive", "eda"}:
        overview = analysis["eda"]
        story.append(Paragraph("Exploratory analysis", styles["MOH1"]))
        story.append(Paragraph(overview["interpretation"], styles["MOBody"]))
        pairs = (overview.get("correlations") or {}).get("top_pairs") or []
        if pairs:
            story.append(
                _table(
                    [[p["a"], p["b"], f"{p['r']:.3f}", p["strength"]] for p in pairs],
                    ["Variable A", "Variable B", "r", "Strength"],
                    [55 * mm, 55 * mm, 22 * mm, 30 * mm],
                )
            )

    if kind in {"executive", "insights"}:
        story.append(PageBreak())
        story.append(Paragraph("Automated analytical insights", styles["MOH1"]))
        story.append(Paragraph(analysis["insights"]["methodology"], styles["MOSmall"]))
        for i, insight in enumerate(analysis["insights"].get("insights", [])[:12], 1):
            block = [
                Paragraph(f"{i}. {insight['question']}", styles["MOH2"]),
                Paragraph(f"Method: {insight['method']}", styles["MOSmall"]),
                Paragraph(insight["interpretation"], styles["MOBody"]),
                Paragraph(
                    "Limitations: " + "; ".join(insight.get("limitations", [])), styles["MOSmall"]
                ),
                Spacer(1, 3),
            ]
            story.append(KeepTogether(block))

    if bundle.get("model_summary"):
        model = bundle["model_summary"]
        story.append(Paragraph("Model evaluation", styles["MOH1"]))
        story.append(
            _table(
                [
                    ["Task", model.get("task", "")],
                    ["Algorithm", model.get("algorithm", "")],
                    ["Target", model.get("target") or "n/a"],
                    ["Validation", model.get("validation", "")],
                    ["Metrics", ", ".join(f"{k}: {v:.4g}" if isinstance(v, (int, float)) else f"{k}: {v}" for k, v in (model.get("metrics") or {}).items())],
                ],
                ["Field", "Value"],
                [35 * mm, 135 * mm],
            )
        )
        story.append(Paragraph(model.get("notes") or "No model notes stored.", styles["MOBody"]))

    story.append(Paragraph("Methodology and limitations", styles["MOH1"]))
    general = [
        "Statistics are descriptive or inferential as labelled; no causal claim is made from observational data.",
        "Data-quality scores are weighted heuristics with documented components, not certifications.",
        "Missing values are handled explicitly by cleaning operations chosen by the user, and every operation is recorded in the lineage log.",
        "Charts in the application are interactive; this PDF carries tabular results and summary charts.",
        "Synthetic demonstration data must always be identified as synthetic.",
    ]
    for item in general:
        story.append(Paragraph(f"• {item}", styles["MOBody"]))
    story.append(Spacer(1, 10))
    story.append(Paragraph("Generated by MYOrchard v2.0", styles["MOSmall"]))

    doc.build(story)
    return buffer.getvalue()


def build_excel(bundle: dict[str, Any], kind: str) -> bytes:
    dataset = bundle["dataset"]
    analysis = bundle["analysis"]
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        overview = pd.DataFrame(
            [
                ["Dataset", dataset.name],
                ["Source", dataset.source],
                ["Domain", dataset.domain],
                ["Generated (UTC)", datetime.now(timezone.utc).isoformat()],
                ["Report kind", kind],
                ["Tables", len(analysis["tables"])],
                ["Rows", sum(e["table"].n_rows for e in analysis["tables"])],
                ["Columns", sum(e["table"].n_columns for e in analysis["tables"])],
            ],
            columns=["Field", "Value"],
        )
        overview.to_excel(writer, sheet_name="Overview", index=False)

        quality_rows = []
        for entry in analysis["tables"]:
            q = entry["quality"] or {}
            for component, value in (q.get("components") or {}).items():
                quality_rows.append(
                    {"Table": entry["name"], "Component": component, "Score": value,
                     "Weight": (q.get("weights") or {}).get(component)}
                )
        if quality_rows:
            pd.DataFrame(quality_rows).to_excel(writer, sheet_name="Quality", index=False)
        issues = []
        for entry in analysis["tables"]:
            for issue in (entry["quality"] or {}).get("issues", []):
                issues.append({"Table": entry["name"], **issue})
        if issues:
            pd.DataFrame(issues).to_excel(writer, sheet_name="Quality issues", index=False)

        if analysis.get("business"):
            biz = analysis["business"]
            pd.DataFrame(biz["kpis"])[["key", "label", "value", "unit", "basis"]].to_excel(
                writer, sheet_name="Commercial KPIs", index=False
            )
            if biz.get("products"):
                pd.DataFrame(biz["products"]).to_excel(writer, sheet_name="Products", index=False)
            if biz.get("customers"):
                pd.DataFrame(biz["customers"]).to_excel(writer, sheet_name="Customers", index=False)
            if biz.get("trend"):
                pd.DataFrame(biz["trend"]).to_excel(writer, sheet_name="Monthly trend", index=False)

        if analysis.get("agri"):
            ag = analysis["agri"]
            pd.DataFrame(ag["kpis"])[["key", "label", "value", "unit", "basis"]].to_excel(
                writer, sheet_name="Agri KPIs", index=False
            )
            if ag.get("varieties"):
                pd.DataFrame(ag["varieties"]).to_excel(writer, sheet_name="Varieties", index=False)
            if ag.get("blocks"):
                pd.DataFrame(ag["blocks"]).to_excel(writer, sheet_name="Blocks", index=False)
            if ag.get("seasons"):
                pd.DataFrame(ag["seasons"]).to_excel(writer, sheet_name="Seasons", index=False)

        insight_rows = [
            {
                "Rank": i,
                "Score": item["score"],
                "Category": item["category"],
                "Question": item["question"],
                "Method": item["method"],
                "Interpretation": item["interpretation"],
                "Limitations": "; ".join(item.get("limitations", [])),
            }
            for i, item in enumerate(analysis["insights"].get("insights", []), 1)
        ]
        if insight_rows:
            pd.DataFrame(insight_rows).to_excel(writer, sheet_name="Insights", index=False)

        for entry in analysis["tables"]:
            profiles = []
            for col in (entry["profile"] or {}).get("columns", []):
                profiles.append(
                    {
                        "Column": col["name"],
                        "Role": col["role"],
                        "Dtype": col["dtype"],
                        "Missing %": col["missing_pct"],
                        "Distinct": col["distinct"],
                        "Mean": (col.get("numeric") or {}).get("mean"),
                        "Median": (col.get("numeric") or {}).get("median"),
                        "Std": (col.get("numeric") or {}).get("std"),
                        "Min": (col.get("numeric") or {}).get("min"),
                        "Max": (col.get("numeric") or {}).get("max"),
                    }
                )
            if profiles:
                sheet = f"Profile {entry['name']}"[:31]
                pd.DataFrame(profiles).to_excel(writer, sheet_name=sheet, index=False)

        if bundle.get("extra_frames"):
            for sheet_name, frame in bundle["extra_frames"].items():
                frame.to_excel(writer, sheet_name=sheet_name[:31], index=False)
    return buffer.getvalue()


def save_report(dataset_id: str, content: bytes, filename: str) -> str:
    directory = settings.reports_dir / dataset_id
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / filename
    path.write_bytes(content)
    return str(path)
