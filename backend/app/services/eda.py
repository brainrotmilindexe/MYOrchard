"""Exploratory data analysis engine.

Every function returns numbers *and* a plain-language interpretation built from
those numbers. Charts are returned as data (histogram bins, scatter samples,
line series) so the frontend can render them without recomputing statistics.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from scipy import stats as sps

from .utils import fmt, pct, sample_frame, safe_div, to_native

STRENGTH_BANDS = ((0.7, "very strong"), (0.5, "strong"), (0.3, "moderate"), (0.1, "weak"), (0.0, "negligible"))
MAX_PLOT_POINTS = 2000


def strength(abs_r: float) -> str:
    for threshold, label in STRENGTH_BANDS:
        if abs_r >= threshold:
            return label
    return "negligible"


def _numeric_series(df: pd.DataFrame, column: str) -> pd.Series:
    if column not in df.columns:
        raise ValueError(f"Column '{column}' does not exist")
    series = pd.to_numeric(df[column], errors="coerce")
    if series.notna().sum() == 0:
        raise ValueError(f"Column '{column}' has no numeric values")
    return series


def histogram(series: pd.Series, bins: int = 30) -> list[dict[str, Any]]:
    clean = series.dropna()
    if clean.empty:
        return []
    if clean.nunique() <= 1:
        value = float(clean.iloc[0])
        return [{"bin_start": value, "bin_end": value, "count": int(len(clean))}]
    counts, edges = np.histogram(clean, bins=min(bins, max(5, int(np.sqrt(len(clean))))))
    return [
        {
            "bin_start": round(float(edges[i]), 4),
            "bin_end": round(float(edges[i + 1]), 4),
            "count": int(counts[i]),
        }
        for i in range(len(counts))
    ]


def univariate(df: pd.DataFrame, column: str) -> dict[str, Any]:
    series = df[column]
    n = int(len(df))
    missing = int(series.isna().sum())
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        num = _numeric_series(df, column)
        clean = num.dropna()
        q1, q3 = float(clean.quantile(0.25)), float(clean.quantile(0.75))
        iqr = q3 - q1
        outliers = clean[(clean < q1 - 1.5 * iqr) | (clean > q3 + 1.5 * iqr)] if iqr > 0 else clean.iloc[0:0]
        mean, median = float(clean.mean()), float(clean.median())
        std = float(clean.std()) if len(clean) > 1 else 0.0
        cv = safe_div(std, mean) if mean else None
        skew = float(clean.skew()) if len(clean) > 2 else 0.0
        shape = "symmetric"
        if abs(skew) > 1:
            shape = "strongly right-skewed" if skew > 0 else "strongly left-skewed"
        elif abs(skew) > 0.5:
            shape = "moderately right-skewed" if skew > 0 else "moderately left-skewed"
        spread = f"Coefficient of variation {pct(cv, 1)}" if cv is not None else "CV not defined"
        interpretation = (
            f"Across {len(clean):,} observations '{column}' averages {fmt(mean)} "
            f"(median {fmt(median)}, SD {fmt(std)}). The distribution is {shape} "
            f"with a range of {fmt(float(clean.min()))} to {fmt(float(clean.max()))}. "
            f"{spread}. {len(outliers):,} observation(s) fall outside 1.5x the "
            f"interquartile range; these are flagged for investigation, not treated as errors."
        )
        return to_native(
            {
                "column": column,
                "kind": "numeric",
                "n": n,
                "missing": missing,
                "missing_pct": round(missing / n * 100, 2) if n else 0,
                "stats": {
                    "count": int(clean.count()),
                    "mean": mean,
                    "median": median,
                    "std": std,
                    "variance": std**2,
                    "min": float(clean.min()),
                    "max": float(clean.max()),
                    "q1": q1,
                    "q3": q3,
                    "p05": float(clean.quantile(0.05)),
                    "p95": float(clean.quantile(0.95)),
                    "iqr": iqr,
                    "skew": skew,
                    "kurtosis": float(clean.kurtosis()) if len(clean) > 3 else 0.0,
                    "coefficient_of_variation": cv,
                    "zeros": int((clean == 0).sum()),
                    "negatives": int((clean < 0).sum()),
                    "mode": float(clean.mode().iloc[0]) if not clean.mode().empty else None,
                },
                "histogram": histogram(num),
                "box": {
                    "min": float(clean.min()),
                    "q1": q1,
                    "median": median,
                    "q3": q3,
                    "max": float(clean.max()),
                    "lower_fence": q1 - 1.5 * iqr,
                    "upper_fence": q3 + 1.5 * iqr,
                    "outlier_count": int(len(outliers)),
                    "outliers": [float(v) for v in outliers.head(50)],
                },
                "interpretation": interpretation,
                "caveats": [
                    "Mean and standard deviation are sensitive to extreme values; compare with the median.",
                    "An outlier may be a real record (a record harvest, a data-entry error, a bulk order).",
                ],
            }
        )

    clean = series.dropna().astype(str)
    counts = clean.value_counts()
    total = int(counts.sum())
    top_share = safe_div(float(counts.iloc[0]), total) if total else None
    entropy = float(-(counts / total * np.log2(counts / total)).sum()) if total else 0.0
    concentration = (
        f"The most frequent value, '{counts.index[0]}', accounts for {pct(top_share)} of records."
        if total
        else "No values available."
    )
    return to_native(
        {
            "column": column,
            "kind": "categorical",
            "n": n,
            "missing": missing,
            "missing_pct": round(missing / n * 100, 2) if n else 0,
            "stats": {
                "distinct": int(counts.size),
                "top": str(counts.index[0]) if total else None,
                "top_count": int(counts.iloc[0]) if total else 0,
                "entropy_bits": entropy,
                "singletons": int((counts == 1).sum()),
            },
            "frequencies": [
                {"value": str(k), "count": int(v), "pct": round(v / total * 100, 2)}
                for k, v in counts.head(25).items()
            ],
            "interpretation": (
                f"'{column}' has {counts.size:,} distinct values across {total:,} non-missing "
                f"records. {concentration} Concentration is "
                f"{'high' if (top_share or 0) > 0.5 else 'moderate' if (top_share or 0) > 0.25 else 'low'}, "
                f"which affects how much a group-level comparison can generalise."
            ),
            "caveats": [
                "Rare categories may be too small for reliable subgroup statistics.",
                "Category labels are compared exactly; check for case or spelling variants.",
            ],
        }
    )


def bivariate_numeric(df: pd.DataFrame, x: str, y: str) -> dict[str, Any]:
    pair = df[[x, y]].apply(pd.to_numeric, errors="coerce").dropna()
    if len(pair) < 3:
        raise ValueError("Not enough paired numeric observations for this comparison")
    pearson_r, pearson_p = sps.pearsonr(pair[x], pair[y])
    spearman_r, spearman_p = sps.spearmanr(pair[x], pair[y])
    slope, intercept, r_value, p_value, std_err = sps.linregress(pair[x], pair[y])
    plot = sample_frame(pair, MAX_PLOT_POINTS)
    direction = "positive" if pearson_r > 0 else "negative" if pearson_r < 0 else "no"
    return to_native(
        {
            "x": x,
            "y": y,
            "n": int(len(pair)),
            "pearson": {"r": pearson_r, "p_value": pearson_p},
            "spearman": {"rho": spearman_r, "p_value": spearman_p},
            "linear_fit": {"slope": slope, "intercept": intercept, "stderr": std_err, "r_squared": r_value**2},
            "points": {"x": plot[x].tolist(), "y": plot[y].tolist()},
            "interpretation": (
                f"There is a {strength(abs(pearson_r))} {direction} linear association between "
                f"'{x}' and '{y}' (Pearson r = {pearson_r:.3f}, p = {p_value:.3g}, n = {len(pair):,}); "
                f"the linear model explains {r_value**2:.1%} of the variance in '{y}'. "
                f"The rank correlation (Spearman rho = {spearman_r:.3f}) "
                f"{'agrees' if abs(pearson_r - spearman_r) < 0.15 else 'differs'}, "
                f"suggesting the relationship is "
                f"{'roughly linear' if abs(pearson_r - spearman_r) < 0.15 else 'non-linear or driven by extremes'}."
            ),
            "caveats": [
                "Correlation measures association only and does not establish causation.",
                "A linear coefficient can hide curvature; inspect the scatter plot.",
            ],
        }
    )


def correlation_matrix(df: pd.DataFrame, columns: list[str], method: str = "pearson") -> dict[str, Any]:
    cols = [c for c in columns if c in df.columns]
    numeric = df[cols].apply(pd.to_numeric, errors="coerce")
    usable = [c for c in cols if numeric[c].notna().sum() >= 3 and numeric[c].nunique() > 1]
    if len(usable) < 2:
        raise ValueError("At least two varying numeric columns are required")
    corr = numeric[usable].corr(method="pearson" if method == "pearson" else "spearman")

    pairs: list[dict[str, Any]] = []
    for i, a in enumerate(usable):
        for b in usable[i + 1 :]:
            r = corr.at[a, b]
            if pd.isna(r):
                continue
            pairs.append({"a": a, "b": b, "r": float(r), "abs_r": abs(float(r)), "strength": strength(abs(float(r)))})
    pairs.sort(key=lambda p: -p["abs_r"])

    multicollinear = [p for p in pairs if p["abs_r"] >= 0.8]
    return to_native(
        {
            "method": method,
            "columns": usable,
            "matrix": corr.round(4).values.tolist(),
            "pairs": pairs[:20],
            "top_pairs": pairs[:5],
            "multicollinearity": multicollinear,
            "interpretation": (
                (
                    f"The strongest association is between '{pairs[0]['a']}' and '{pairs[0]['b']}' "
                    f"(r = {pairs[0]['r']:.3f}, {pairs[0]['strength']}). "
                )
                if pairs
                else "No pairwise associations could be computed. "
            )
            + (
                f"{len(multicollinear)} pair(s) exceed |r| >= 0.80, which can destabilise regression "
                "coefficients; consider dropping or combining one of each pair."
                if multicollinear
                else "No pair exceeds |r| >= 0.80, so severe multicollinearity is not indicated."
            ),
            "caveats": [
                "Correlation matrices assume pairwise-complete observations, so each cell may use a different n.",
                "Association is not causation; unmeasured confounders can drive both variables.",
            ],
        }
    )


def pca_analysis(df: pd.DataFrame, columns: list[str], components: int = 3) -> dict[str, Any]:
    cols = [c for c in columns if c in df.columns]
    numeric = df[cols].apply(pd.to_numeric, errors="coerce")
    usable = [c for c in cols if numeric[c].notna().sum() >= 5 and numeric[c].nunique() > 1]
    if len(usable) < 2:
        raise ValueError("PCA needs at least two varying numeric columns")
    data = numeric[usable].dropna()
    if len(data) < 5:
        raise ValueError("Too few complete rows for PCA")
    from sklearn.decomposition import PCA
    from sklearn.preprocessing import StandardScaler

    scaled = StandardScaler().fit_transform(data)
    k = min(components, len(usable), len(data))
    model = PCA(n_components=k, random_state=42).fit(scaled)
    evr = model.explained_variance_ratio_
    loadings = pd.DataFrame(model.components_.T, index=usable, columns=[f"PC{i + 1}" for i in range(k)])
    return to_native(
        {
            "columns": usable,
            "n": int(len(data)),
            "explained_variance_ratio": evr.tolist(),
            "cumulative_variance": np.cumsum(evr).tolist(),
            "loadings": loadings.round(3).reset_index().rename(columns={"index": "variable"}).to_dict(orient="records"),
            "interpretation": (
                f"The first {k} principal components explain {cumsum_pct(evr)} of the total variance in "
                f"{len(usable)} standardised variables. "
                f"PC1 alone explains {evr[0]:.1%}"
                + (
                    f" and is dominated by {dominant(loadings, 'PC1')}."
                    if len(loadings)
                    else "."
                )
            ),
            "caveats": [
                "PCA is applied to standardised values, so it measures co-variation, not economic importance.",
                "Components are linear combinations and are not directly interpretable as business quantities.",
            ],
        }
    )


def cumsum_pct(evr: np.ndarray) -> str:
    return f"{float(np.cumsum(evr)[-1]):.1%}"


def dominant(loadings: pd.DataFrame, component: str) -> str:
    series = loadings[component].abs().sort_values(ascending=False)
    names = list(series.index[:2])
    return " and ".join(f"'{n}'" for n in names)


def group_comparison(df: pd.DataFrame, measure: str, group: str, top: int = 12) -> dict[str, Any]:
    data = df[[measure, group]].copy()
    data[measure] = pd.to_numeric(data[measure], errors="coerce")
    data = data.dropna()
    if data.empty:
        raise ValueError("No paired observations for this grouping")
    summary = (
        data.groupby(group)[measure]
        .agg(["count", "mean", "median", "std", "sum", "min", "max"])
        .sort_values("sum", ascending=False)
        .head(top)
        .reset_index()
    )
    groups = summary[group].astype(str).tolist()
    arrays = [data.loc[data[group].astype(str) == g, measure].values for g in groups]
    arrays = [a for a in arrays if len(a) >= 2]
    stat_text = ""
    if len(arrays) >= 2:
        try:
            f_stat, p_val = sps.f_oneway(*arrays)
            stat_text = (
                f"A one-way ANOVA across the {len(arrays)} largest groups gives F = {f_stat:.3f}, "
                f"p = {p_val:.3g}; differences between group means are "
                f"{'statistically detectable' if p_val < 0.05 else 'not statistically detectable'} "
                f"at alpha = 0.05."
            )
        except Exception:  # noqa: BLE001
            stat_text = ""
    leader = summary.iloc[0] if len(summary) else None
    return to_native(
        {
            "measure": measure,
            "group": group,
            "groups": summary.round(4).to_dict(orient="records"),
            "interpretation": (
                (f"'{groups[0]}' has the highest total {measure} at {fmt(float(leader['sum']))} "
                 f"across {int(leader['count']):,} records, with a mean of {fmt(float(leader['mean']))}. ")
                if leader is not None
                else ""
            )
            + stat_text,
            "caveats": [
                "ANOVA compares means and assumes independent observations and roughly equal variances.",
                "Group totals depend on group size; compare both totals and averages.",
            ],
        }
    )


def temporal(
    df: pd.DataFrame,
    date_column: str,
    measure: str,
    freq: str = "ME",
    agg: str = "sum",
    ma_window: int = 3,
) -> dict[str, Any]:
    if date_column not in df.columns:
        raise ValueError(f"Date column '{date_column}' not found")
    if measure not in df.columns:
        raise ValueError(f"Measure '{measure}' not found")
    dates = pd.to_datetime(df[date_column], errors="coerce", format="mixed")
    values = pd.to_numeric(df[measure], errors="coerce")
    data = pd.DataFrame({"date": dates, "value": values}).dropna()
    if data.empty:
        raise ValueError("No valid date/measure pairs for a time series")
    freq = freq if freq in {"D", "W", "ME", "QE", "YE"} else "ME"
    grouped = data.set_index("date")["value"].resample(freq)
    series = grouped.sum() if agg == "sum" else grouped.mean()
    series = series.dropna()
    if series.empty:
        raise ValueError("The requested frequency produced an empty series")

    moving_avg = series.rolling(window=min(ma_window, max(1, len(series))), min_periods=1).mean()
    first, last = float(series.iloc[0]), float(series.iloc[-1])
    change_pct = safe_div(last - first, abs(first)) if first else None
    pct_changes = series.pct_change().dropna()
    volatility = float(pct_changes.std()) if len(pct_changes) > 1 else 0.0
    autocorr = None
    if len(series) > 3:
        try:
            autocorr = float(series.autocorr(lag=1))
        except Exception:  # noqa: BLE001
            autocorr = None

    seasonality: list[dict[str, Any]] = []
    if freq in {"D", "W", "ME"} and len(series) >= 24:
        month_index = series.groupby(series.index.month).mean()
        overall = float(series.mean())
        if overall:
            seasonality = [
                {"month": int(m), "index": round(float(v) / overall * 100, 2)}
                for m, v in month_index.items()
            ]

    decomposition = None
    if freq == "ME" and len(series) >= 24:
        try:
            from statsmodels.tsa.seasonal import seasonal_decompose

            dec = seasonal_decompose(series, model="additive", period=12, extrapolate_trend="period")
            decomposition = {
                "period": 12,
                "trend": [
                    {"date": idx.isoformat(), "value": round(float(v), 4)}
                    for idx, v in dec.trend.dropna().items()
                ],
                "seasonal": [
                    {"date": idx.isoformat(), "value": round(float(v), 4)}
                    for idx, v in dec.seasonal.dropna().items()
                ],
            }
        except Exception:  # noqa: BLE001
            decomposition = None

    lag_1_corr = None
    if len(series) > 3:
        try:
            lag_1_corr = float(series.corr(series.shift(1)))
        except Exception:  # noqa: BLE001
            lag_1_corr = None

    strongest_season = max(seasonality, key=lambda s: s["index"]) if seasonality else None
    return to_native(
        {
            "date_column": date_column,
            "measure": measure,
            "frequency": freq,
            "aggregation": agg,
            "points": [
                {"date": idx.isoformat(), "value": float(v), "moving_average": float(moving_avg.loc[idx])}
                for idx, v in series.items()
            ],
            "summary": {
                "periods": int(len(series)),
                "first": first,
                "last": last,
                "total": float(series.sum()),
                "mean": float(series.mean()),
                "change_pct": change_pct,
                "volatility": volatility,
                "autocorrelation_lag1": autocorr,
                "lag1_correlation": lag_1_corr,
                "peak": {"date": series.idxmax().isoformat(), "value": float(series.max())},
                "trough": {"date": series.idxmin().isoformat(), "value": float(series.min())},
            },
            "seasonality": seasonality,
            "decomposition": decomposition,
            "change_points": detect_change_points(series),
            "interpretation": (
                f"'{measure}' totals {fmt(float(series.sum()))} over {len(series)} {freq_label(freq)} periods. "
                f"It moved from {fmt(first)} to {fmt(last)} "
                + (f"({change_pct:+.1%}). " if change_pct is not None else ". ")
                + (
                    f"The peak is {fmt(float(series.max()))} in {series.idxmax().strftime('%Y-%m')} "
                    f"and the trough {fmt(float(series.min()))} in {series.idxmin().strftime('%Y-%m')}. "
                )
                + (f"Month-of-year seasonality is strongest in month {strongest_season['month']} "
                   f"(index {strongest_season['index']:.0f} = {strongest_season['index'] - 100:+.0f}% vs average). "
                   if strongest_season else "")
                + (f"Period-to-period volatility (SD of changes) is {volatility:.1%}. " if volatility else "")
            ),
            "caveats": [
                "Aggregation choice (sum vs mean) changes the series; the aggregation used is shown above.",
                "Seasonality is estimated from the available history only and may not repeat.",
                "Change points are indicative screening results, not formal structural-break tests.",
            ],
        }
    )


def freq_label(freq: str) -> str:
    return {"D": "daily", "W": "weekly", "ME": "monthly", "QE": "quarterly", "YE": "yearly"}.get(freq, freq)


def detect_change_points(series: pd.Series, max_points: int = 3) -> list[dict[str, Any]]:
    """Simple mean-shift screening: compare 3-period windows on both sides."""
    if len(series) < 8:
        return []
    values = series.values.astype(float)
    scores: list[tuple[int, float]] = []
    window = 3
    for i in range(window, len(values) - window):
        before = values[i - window : i].mean()
        after = values[i : i + window].mean()
        denom = abs(before) if abs(before) > 1e-9 else 1.0
        scores.append((i, abs(after - before) / denom))
    scores.sort(key=lambda s: -s[1])
    points = []
    used: list[int] = []
    for idx, score in scores:
        if any(abs(idx - u) < 3 for u in used):
            continue
        used.append(idx)
        points.append(
            {
                "date": series.index[idx].isoformat(),
                "shift_pct": round(float(score) * 100, 2),
                "before_mean": round(float(values[max(0, idx - window) : idx].mean()), 4),
                "after_mean": round(float(values[idx : idx + window].mean()), 4),
            }
        )
        if len(points) >= max_points:
            break
    return sorted(points, key=lambda p: p["date"])


def missingness(df: pd.DataFrame) -> dict[str, Any]:
    n = len(df)
    by_col = [
        {
            "column": str(c),
            "missing": int(df[c].isna().sum()),
            "pct": round(float(df[c].isna().mean()) * 100, 2),
        }
        for c in df.columns
    ]
    by_col.sort(key=lambda c: -c["pct"])
    total_cells = n * max(1, len(df.columns))
    return to_native(
        {
            "rows": n,
            "columns": len(df.columns),
            "missing_cells": int(df.isna().sum().sum()),
            "missing_pct": round(float(df.isna().sum().sum()) / total_cells * 100, 2) if total_cells else 0,
            "by_column": by_col,
            "complete_rows": int(df.dropna().shape[0]),
            "interpretation": (
                f"{int(df.isna().sum().sum()):,} of {total_cells:,} cells are empty "
                f"({float(df.isna().sum().sum()) / total_cells * 100 if total_cells else 0:.2f}%). "
                f"{int(df.dropna().shape[0]):,} of {n:,} rows are complete in every column."
            ),
        }
    )


def overview(df: pd.DataFrame, profile: dict[str, Any]) -> dict[str, Any]:
    """Automatic EDA selection: what can and should be analysed here."""
    numeric = [c["name"] for c in profile["columns"] if "numeric" in c]
    categorical = [c for c in profile["categorical_columns"] if c in df.columns]
    dates = [c for c in profile.get("date_columns", [])]
    high_missing = [c["name"] for c in profile["columns"] if c["missing_pct"] > 20]

    corr_summary = None
    if len(numeric) >= 2:
        try:
            cm = correlation_matrix(df, numeric[:12])
            corr_summary = {"top_pairs": cm["top_pairs"], "multicollinearity": len(cm["multicollinearity"])}
        except ValueError:
            corr_summary = None

    group_summary = None
    if numeric and categorical:
        try:
            gc = group_comparison(df, numeric[0], categorical[0], top=6)
            group_summary = {"measure": numeric[0], "group": categorical[0], "groups": gc["groups"][:6]}
        except (ValueError, KeyError):
            group_summary = None

    suggestions = []
    if numeric:
        suggestions.append(
            {
                "analysis": "univariate",
                "column": numeric[0],
                "question": f"How is '{numeric[0]}' distributed, and are there unusual records?",
            }
        )
    if len(numeric) >= 2:
        suggestions.append(
            {
                "analysis": "correlation",
                "columns": numeric[: min(8, len(numeric))],
                "question": "Which numeric variables move together?",
            }
        )
    if numeric and categorical:
        suggestions.append(
            {
                "analysis": "group_comparison",
                "measure": numeric[0],
                "group": categorical[0],
                "question": f"Does '{numeric[0]}' differ across '{categorical[0]}' categories?",
            }
        )
    if dates and numeric:
        suggestions.append(
            {
                "analysis": "temporal",
                "date_column": dates[0]["column"],
                "measure": numeric[0],
                "question": f"How does '{numeric[0]}' evolve over time?",
            }
        )

    return to_native(
        {
            "table": profile.get("table"),
            "shape": {"rows": int(df.shape[0]), "columns": int(df.shape[1])},
            "variable_mix": {
                "numeric": len(numeric),
                "categorical": len(categorical),
                "date": len(dates),
                "identifier": len([c for c in profile["columns"] if c["role"] == "identifier"]),
            },
            "numeric_columns": numeric,
            "categorical_columns": categorical,
            "date_columns": dates,
            "high_missing_columns": high_missing,
            "duplicate_rows": profile.get("duplicate_rows", 0),
            "correlations": corr_summary,
            "group_comparison": group_summary,
            "missingness": missingness(df),
            "suggestions": suggestions,
            "interpretation": (
                f"The table has {df.shape[0]:,} rows and {df.shape[1]} columns: {len(numeric)} numeric, "
                f"{len(categorical)} categorical and {len(dates)} date variable(s). "
                + (
                    f"{len(high_missing)} column(s) are more than 20% missing. "
                    if high_missing
                    else "No column is more than 20% missing. "
                )
                + (
                    f"The strongest association is '{corr_summary['top_pairs'][0]['a']}' with "
                    f"'{corr_summary['top_pairs'][0]['b']}' (r = {corr_summary['top_pairs'][0]['r']:.2f}). "
                    if corr_summary and corr_summary["top_pairs"]
                    else ""
                )
                + "Suggested analyses below are chosen from the variable types actually present."
            ),
        }
    )
