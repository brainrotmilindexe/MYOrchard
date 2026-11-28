"""Transparent data-quality scoring.

Formula (documented in docs/METHODOLOGY.md and exposed in the API):

    score = 100 * ( 0.30*completeness + 0.20*validity + 0.15*uniqueness
                  + 0.15*consistency + 0.10*coverage + 0.10*integrity )

Each component is in [0, 1] and is reported with the raw inputs used, so the
score can be recomputed by hand. Nothing here modifies the data.
"""

from __future__ import annotations

from typing import Any

WEIGHTS = {
    "completeness": 0.30,
    "validity": 0.20,
    "uniqueness": 0.15,
    "consistency": 0.15,
    "coverage": 0.10,
    "integrity": 0.10,
}

GRADE_BANDS = (
    (90, "A", "Excellent"),
    (80, "B", "Good"),
    (70, "C", "Acceptable"),
    (60, "D", "Weak"),
    (0, "E", "Poor"),
)


def _grade(score: float) -> tuple[str, str]:
    for threshold, letter, label in GRADE_BANDS:
        if score >= threshold:
            return letter, label
    return "E", "Poor"


def score_table(profile: dict[str, Any], relationships: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    columns = profile.get("columns", [])
    n_rows = profile.get("n_rows", 0) or 0
    n_cols = profile.get("n_columns", 0) or 0
    issues: list[dict[str, Any]] = []

    if n_rows == 0:
        empty_components = {key: 0.0 for key in WEIGHTS}
        return {
            "score": 0.0,
            "grade": "E",
            "label": "Poor",
            "components": empty_components,
            "weights": WEIGHTS,
            "formula": "100 * Σ weight_i * component_i",
            "inputs": {
                "mean_missing_rate": 1.0,
                "duplicate_pct": 0.0,
                "inconsistent_columns": 0,
                "populated_columns": 0,
                "total_columns": n_cols,
                "relationships_checked": len(relationships or []),
            },
            "issues": [
                {
                    "severity": "high",
                    "category": "coverage",
                    "column": None,
                    "message": "Table has no rows.",
                }
            ],
            "issue_counts": {"high": 1, "medium": 0, "low": 0},
            "notes": [
                "An empty table cannot support any analysis.",
                "Re-upload the source or reset the table from the raw version.",
            ],
        }

    # --- completeness: mean missing rate across columns (+ fully empty columns)
    if n_cols:
        missing_rates = [c.get("missing_pct", 0.0) / 100 for c in columns]
        mean_missing = sum(missing_rates) / n_cols
        completeness = max(0.0, 1.0 - mean_missing)
        for c in columns:
            if c.get("missing_pct", 0) >= 50:
                issues.append(
                    {
                        "severity": "high" if c["missing_pct"] >= 80 else "medium",
                        "category": "completeness",
                        "column": c["name"],
                        "message": f"{c['missing_pct']:.1f}% of values are missing.",
                    }
                )
            elif c.get("missing_pct", 0) > 0:
                issues.append(
                    {
                        "severity": "low",
                        "category": "completeness",
                        "column": c["name"],
                        "message": f"{c['missing_pct']:.1f}% of values are missing.",
                    }
                )
    else:
        mean_missing, completeness = 1.0, 0.0

    # --- validity: unparseable dates, negative quantities, constant numeric columns
    checks = 0
    failures = 0
    for c in columns:
        if c.get("role") == "date":
            checks += 1
            reason = c.get("role_reason", "")
            if "did not parse" in reason:
                try:
                    frac = float(reason.split(" ")[-3].strip("%").strip(".")) / 100
                except (ValueError, IndexError):
                    frac = 0.0
                failures += frac
                if frac > 0.02:
                    issues.append(
                        {
                            "severity": "medium",
                            "category": "validity",
                            "column": c["name"],
                            "message": f"Roughly {frac:.1%} of date values failed to parse.",
                        }
                    )
        num = c.get("numeric")
        if num and c.get("role") in {"quantity", "money", "price", "cost", "area", "yield"}:
            checks += 1
            if num.get("negatives", 0) > 0:
                failures += min(1.0, num["negatives"] / max(1, c.get("non_null", 1)))
                issues.append(
                    {
                        "severity": "high",
                        "category": "validity",
                        "column": c["name"],
                        "message": f"{num['negatives']} negative value(s) in a non-negative field.",
                    }
                )
        if c.get("is_constant") and n_rows > 1:
            issues.append(
                {
                    "severity": "low",
                    "category": "validity",
                    "column": c["name"],
                    "message": "Column is constant and cannot support comparison.",
                }
            )
    validity = 1.0 if checks == 0 else max(0.0, 1.0 - failures / checks)

    # --- uniqueness: duplicate full rows
    dup_pct = profile.get("duplicate_pct", 0.0)
    uniqueness = max(0.0, 1.0 - dup_pct / 100)
    if profile.get("duplicate_rows", 0):
        issues.append(
            {
                "severity": "high" if dup_pct > 5 else "medium",
                "category": "uniqueness",
                "column": None,
                "message": f"{profile['duplicate_rows']} duplicate row(s) ({dup_pct:.2f}% of records).",
            }
        )

    # --- consistency: case/whitespace variants, mixed types
    inconsistent_cols = 0
    for c in columns:
        for issue in c.get("consistency_issues", []):
            if issue["kind"] in {"case_variants", "whitespace", "mixed_types"}:
                inconsistent_cols += 1
                issues.append(
                    {
                        "severity": "medium" if issue["kind"] == "mixed_types" else "low",
                        "category": "consistency",
                        "column": c["name"],
                        "message": f"{issue['message']} ({issue['count']} affected value group(s))",
                    }
                )
                break
    consistency = 1.0 - (inconsistent_cols / n_cols if n_cols else 0.0)

    # --- coverage: populated share of the table and column presence
    populated_cols = sum(1 for c in columns if c.get("non_null", 0) > 0)
    coverage = (populated_cols / n_cols) if n_cols else 0.0
    if n_rows == 0:
        coverage = 0.0
        issues.append(
            {"severity": "high", "category": "coverage", "column": None, "message": "Table has no rows."}
        )

    # --- integrity: referential integrity for detected relationships
    rels = relationships or []
    broken = [r for r in rels if r.get("orphan_pct", 0) > 1.0]
    integrity = 1.0 - (len(broken) / len(rels)) if rels else 1.0
    for r in broken:
        issues.append(
            {
                "severity": "medium",
                "category": "integrity",
                "column": r.get("child_column"),
                "message": (
                    f"{r['orphan_pct']:.1f}% of values in {r.get('child_table')}.{r.get('child_column')} "
                    f"have no match in {r.get('parent_table')}.{r.get('parent_column')}."
                ),
            }
        )

    components = {
        "completeness": round(completeness, 4),
        "validity": round(validity, 4),
        "uniqueness": round(uniqueness, 4),
        "consistency": round(consistency, 4),
        "coverage": round(coverage, 4),
        "integrity": round(integrity, 4),
    }
    score = round(100 * sum(WEIGHTS[k] * components[k] for k in WEIGHTS), 2)
    letter, label = _grade(score)
    severity_order = {"high": 0, "medium": 1, "low": 2}
    issues.sort(key=lambda i: severity_order.get(i["severity"], 3))

    return {
        "score": score,
        "grade": letter,
        "label": label,
        "components": components,
        "weights": WEIGHTS,
        "formula": "100 * Σ weight_i * component_i",
        "inputs": {
            "mean_missing_rate": round(mean_missing, 4),
            "duplicate_pct": dup_pct,
            "inconsistent_columns": inconsistent_cols,
            "populated_columns": populated_cols,
            "total_columns": n_cols,
            "relationships_checked": len(rels),
        },
        "issues": issues[:60],
        "issue_counts": {
            sev: sum(1 for i in issues if i["severity"] == sev) for sev in ("high", "medium", "low")
        },
        "notes": [
            "A high score does not guarantee analytical suitability; check variable coverage.",
            "Outliers are flagged for investigation, not scored as errors.",
        ],
    }


def combined_score(quality_by_table: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Row-weighted quality score across tables."""
    total_rows = sum(q.get("inputs", {}).get("total_columns", 0) for q in quality_by_table.values())
    if not quality_by_table:
        return {"score": None}
    weights = {}
    for name, q in quality_by_table.items():
        rows = q.get("rows", 0) or 1
        weights[name] = rows
    denom = sum(weights.values())
    score = sum(quality_by_table[n]["score"] * weights[n] for n in quality_by_table) / denom
    return {"score": round(score, 2), "tables": len(quality_by_table), "weighting": "rows per table"}
