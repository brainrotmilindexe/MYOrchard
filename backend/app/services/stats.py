"""Statistical testing engine.

Design rules:
* every procedure reports its purpose, assumptions, test statistic, p-value,
  effect size, plain-language result and limitations;
* assumption checks are run and reported, but a violated assumption is a
  warning, not a silent failure;
* significance is never described as practical importance, and observational
  association is never described as causation.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from scipy import stats as sps

from .utils import fmt, to_native

ALPHA_DEFAULT = 0.05

TEST_META: dict[str, dict[str, Any]] = {
    "one_sample_ttest": {
        "label": "One-sample t-test",
        "purpose": "Test whether a sample mean differs from a hypothesised value.",
        "assumptions": ["Observations are independent", "The sample mean is approximately normal (n large or symmetric data)"],
        "effect_size": "Cohen's d",
    },
    "two_sample_ttest": {
        "label": "Student's two-sample t-test",
        "purpose": "Compare the means of two independent groups assuming equal variances.",
        "assumptions": ["Independent groups", "Approximately normal within groups", "Equal variances"],
        "effect_size": "Cohen's d",
    },
    "welch_ttest": {
        "label": "Welch's two-sample t-test",
        "purpose": "Compare two independent group means without assuming equal variances.",
        "assumptions": ["Independent groups", "Approximately normal within groups"],
        "effect_size": "Cohen's d",
    },
    "paired_ttest": {
        "label": "Paired t-test",
        "purpose": "Test whether the mean of paired differences is zero.",
        "assumptions": ["Pairs are matched", "Differences are approximately normal"],
        "effect_size": "Cohen's d (paired)",
    },
    "mann_whitney": {
        "label": "Mann-Whitney U test",
        "purpose": "Non-parametric comparison of the distribution of two independent groups.",
        "assumptions": ["Independent groups", "Observations are ordinal or continuous"],
        "effect_size": "Rank-biserial correlation",
    },
    "wilcoxon": {
        "label": "Wilcoxon signed-rank test",
        "purpose": "Non-parametric paired comparison of two related samples.",
        "assumptions": ["Paired observations", "Differences roughly symmetric"],
        "effect_size": "Rank-biserial correlation",
    },
    "anova": {
        "label": "One-way ANOVA",
        "purpose": "Compare means across three or more independent groups.",
        "assumptions": ["Independent groups", "Approximately normal residuals", "Equal variances"],
        "effect_size": "Eta squared",
    },
    "kruskal": {
        "label": "Kruskal-Wallis H test",
        "purpose": "Non-parametric comparison of three or more group distributions.",
        "assumptions": ["Independent groups", "Ordinal or continuous outcome"],
        "effect_size": "Epsilon squared",
    },
    "chi_square": {
        "label": "Chi-square test of independence",
        "purpose": "Test whether two categorical variables are associated.",
        "assumptions": ["Independent observations", "Expected count >= 5 in most cells"],
        "effect_size": "Cramer's V",
    },
    "correlation": {
        "label": "Correlation significance test",
        "purpose": "Test whether a linear association differs from zero.",
        "assumptions": ["Independent pairs", "Bivariate normality for the t approximation"],
        "effect_size": "r (shared variance r squared)",
    },
}


def _normality_check(series: np.ndarray) -> dict[str, Any]:
    values = np.asarray(series, dtype=float)
    if len(values) < 3:
        return {"test": "none", "statistic": None, "p_value": None, "assumption_met": None,
                "note": "Too few observations to assess normality."}
    if len(values) <= 5000:
        stat, p = sps.shapiro(values)
        return {
            "test": "Shapiro-Wilk",
            "statistic": float(stat),
            "p_value": float(p),
            "assumption_met": bool(p >= 0.05),
            "note": "p >= 0.05 is consistent with normality; with large samples tiny departures become significant.",
        }
    skew = float(pd.Series(values).skew())
    return {
        "test": "skewness heuristic",
        "statistic": skew,
        "p_value": None,
        "assumption_met": bool(abs(skew) < 1),
        "note": "Sample too large for Shapiro-Wilk; |skew| < 1 is treated as approximately normal.",
    }


def _levene_check(groups: list[np.ndarray]) -> dict[str, Any]:
    usable = [g for g in groups if len(g) >= 2]
    if len(usable) < 2:
        return {"test": "Levene", "statistic": None, "p_value": None, "assumption_met": None,
                "note": "Needs at least two groups with two or more observations."}
    stat, p = sps.levene(*usable, center="median")
    return {
        "test": "Levene (median-centred)",
        "statistic": float(stat),
        "p_value": float(p),
        "assumption_met": bool(p >= 0.05),
        "note": "p >= 0.05 is consistent with equal variances.",
    }


def cohens_d(a: np.ndarray, b: np.ndarray) -> float | None:
    a, b = np.asarray(a, float), np.asarray(b, float)
    if len(a) < 2 or len(b) < 2:
        return None
    na, nb = len(a), len(b)
    pooled = np.sqrt(((na - 1) * a.var(ddof=1) + (nb - 1) * b.var(ddof=1)) / (na + nb - 2))
    if pooled == 0:
        return None
    return float((a.mean() - b.mean()) / pooled)


def _d_label(d: float | None) -> str:
    if d is None:
        return "not computable"
    a = abs(d)
    band = "negligible" if a < 0.2 else "small" if a < 0.5 else "medium" if a < 0.8 else "large"
    return f"{band} (d = {d:.2f})"


def _mean_ci(series: np.ndarray, alpha: float = ALPHA_DEFAULT) -> tuple[float, float]:
    n = len(series)
    if n < 2:
        return float(series.mean()), float(series.mean())
    se = series.std(ddof=1) / np.sqrt(n)
    tcrit = sps.t.ppf(1 - alpha / 2, n - 1)
    return float(series.mean() - tcrit * se), float(series.mean() + tcrit * se)


def _result(
    test: str,
    statistic: float,
    p_value: float,
    alpha: float,
    effect: dict[str, Any],
    extra: dict[str, Any],
    interpretation: str,
    assumptions: dict[str, Any] | None = None,
) -> dict[str, Any]:
    meta = TEST_META.get(test, {})
    return to_native(
        {
            "test": test,
            "label": meta.get("label", test),
            "purpose": meta.get("purpose", ""),
            "why_appropriate": extra.pop("why_appropriate", ""),
            "statistic": statistic,
            "p_value": p_value,
            "alpha": alpha,
            "significant": bool(p_value < alpha),
            "effect_size": effect,
            "assumptions": assumptions or {},
            "assumption_summary": _assumption_summary(assumptions),
            "details": extra,
            "interpretation": interpretation,
            "limitations": extra.pop("limitations", [
                "A p-value is the probability of data this extreme if the null hypothesis were true; it is not the probability that the null is true.",
                "Statistical significance is not practical importance; consider the effect size and the decision context.",
                "This test describes association in the observed sample, not causation.",
            ]),
        }
    )


def _assumption_summary(assumptions: dict[str, Any] | None) -> str:
    if not assumptions:
        return "No assumption checks were applicable."
    parts = []
    for name, check in assumptions.items():
        if not isinstance(check, dict):
            continue
        met = check.get("assumption_met")
        verdict = "met" if met is True else "not met" if met is False else "not assessed"
        parts.append(f"{name}: {verdict} ({check.get('test', 'check')})")
    return "; ".join(parts) if parts else "No assumption checks were applicable."


def _series(df: pd.DataFrame, column: str) -> pd.Series:
    if column not in df.columns:
        raise ValueError(f"Column '{column}' not found")
    return pd.to_numeric(df[column], errors="coerce").dropna()


def _two_groups(df: pd.DataFrame, measure: str, group: str, group_a: str | None, group_b: str | None):
    data = df[[measure, group]].copy()
    data[measure] = pd.to_numeric(data[measure], errors="coerce")
    data = data.dropna()
    if data.empty:
        raise ValueError("No paired observations for the selected measure and grouping")
    levels = [str(v) for v in data[group].dropna().unique()]
    if len(levels) < 2:
        raise ValueError(f"'{group}' has fewer than two categories")
    a = group_a if group_a in levels else levels[0]
    b = group_b if group_b in levels else levels[1]
    return data.loc[data[group].astype(str) == a, measure].values, data.loc[data[group].astype(str) == b, measure].values, a, b


def run_test(df: pd.DataFrame, test: str, measure: str | None, group: str | None, group_b: str | None, mu: float, alpha: float) -> dict[str, Any]:
    if test == "auto":
        if group and group in df.columns and measure:
            levels = df[group].dropna().astype(str).nunique()
            test = "welch_ttest" if levels == 2 else "anova"
        elif measure:
            test = "one_sample_ttest"
        elif group and group_b:
            test = "chi_square"
        else:
            raise ValueError("Provide a numeric measure (and optionally a grouping column)")

    if test == "chi_square":
        if not group or not group_b:
            raise ValueError("Chi-square needs two categorical columns")
        table = pd.crosstab(df[group].astype(str), df[group_b].astype(str))
        if table.shape[0] < 2 or table.shape[1] < 2:
            raise ValueError("Both categorical columns need at least two levels")
        chi2, p, dof, expected = sps.chi2_contingency(table)
        n = int(table.values.sum())
        v = float(np.sqrt(chi2 / (n * (min(table.shape) - 1)))) if n else None
        small = int((expected < 5).sum())
        interpretation = (
            f"The chi-square test on a {table.shape[0]}x{table.shape[1]} table gives chi2 = {chi2:.3f} "
            f"with {dof} degrees of freedom and p = {p:.3g} (n = {n:,}). "
            + (
                "There is evidence of an association between the two categorical variables. "
                if p < alpha
                else "There is no statistically detectable association at this alpha. "
            )
            + (f"Cramer's V = {v:.3f} indicates a {'small' if v < 0.3 else 'moderate' if v < 0.5 else 'large'} association. "
               if v is not None else "")
            + ("Some expected counts are below 5, so the approximation is less reliable."
               if small else "Expected counts are adequate for the chi-square approximation.")
        )
        return _result(
            "chi_square", float(chi2), float(p), alpha,
            {"name": "Cramer's V", "value": v},
            {
                "n": n,
                "dof": int(dof),
                "table": {"index": table.index.tolist(), "columns": table.columns.tolist(), "values": table.values.tolist()},
                "expected_below_5": small,
                "why_appropriate": "Both variables are categorical, so a contingency-table test is the correct comparison.",
            },
            interpretation,
            {"expected_counts": {"test": f"{small} cells < 5", "assumption_met": small == 0}},
        )

    if test == "correlation":
        if not measure or not group:
            raise ValueError("Correlation needs two numeric columns (measure and group fields)")
        pair = df[[measure, group]].apply(pd.to_numeric, errors="coerce").dropna()
        if len(pair) < 3:
            raise ValueError("Not enough paired numeric observations")
        r, p = sps.pearsonr(pair[measure], pair[group])
        interpretation = (
            f"Pearson r = {r:.3f} with p = {p:.3g} (n = {len(pair):,}). "
            f"The linear association is {'statistically detectable' if p < alpha else 'not statistically detectable'} "
            f"at alpha = {alpha}, and r squared = {r**2:.3f} means the linear relationship accounts for {r**2:.1%} of variance."
        )
        return _result(
            "correlation", float(r), float(p), alpha,
            {"name": "r squared", "value": float(r**2)},
            {"n": int(len(pair)), "x": measure, "y": group,
             "why_appropriate": "Both variables are numeric and the question is about a linear association."},
            interpretation,
            {"linearity": {"test": "visual/rank comparison recommended", "assumption_met": None}},
        )

    if test == "one_sample_ttest":
        if not measure:
            raise ValueError("A numeric measure is required")
        values = _series(df, measure).values
        if len(values) < 2:
            raise ValueError("At least two observations are required")
        stat, p = sps.ttest_1samp(values, mu)
        d = float((values.mean() - mu) / values.std(ddof=1)) if values.std(ddof=1) else None
        lo, hi = _mean_ci(values, alpha)
        interpretation = (
            f"The sample mean of '{measure}' is {fmt(float(values.mean()))} against a hypothesised {fmt(mu)} "
            f"(difference {fmt(float(values.mean() - mu))}, 95% CI of the mean {fmt(lo)} to {fmt(hi)}). "
            f"t = {stat:.3f}, p = {p:.3g}, n = {len(values):,}. "
            + ("The difference is statistically detectable. " if p < alpha else "The difference is not statistically detectable. ")
            + f"The standardised effect size is {_d_label(d)}."
        )
        return _result(
            "one_sample_ttest", float(stat), float(p), alpha,
            {"name": "Cohen's d", "value": d},
            {"n": int(len(values)), "sample_mean": float(values.mean()), "hypothesised_mean": mu,
             "difference": float(values.mean() - mu), "ci_95_mean": [lo, hi],
             "why_appropriate": "A single numeric variable is compared with a fixed reference value."},
            interpretation,
            {"normality": _normality_check(values)},
        )

    if test in {"two_sample_ttest", "welch_ttest", "mann_whitney"}:
        if not measure or not group:
            raise ValueError("A numeric measure and a grouping column are required")
        a, b, name_a, name_b = _two_groups(df, measure, group, group_b, None)
        if test == "mann_whitney":
            stat, p = sps.mannwhitneyu(a, b, alternative="two-sided")
            n1, n2 = len(a), len(b)
            rb = float(1 - (2 * stat) / (n1 * n2)) if n1 and n2 else None
            effect = {"name": "Rank-biserial correlation", "value": rb}
            label = "Mann-Whitney U"
            assumptions = {
                "independence": {"test": "design assumption", "assumption_met": None},
                "distribution_shape": {"test": "similar shape recommended", "assumption_met": None},
            }
            why = "A rank-based test is appropriate when normality is doubtful or the outcome is ordinal."
        else:
            equal_var = test == "two_sample_ttest"
            stat, p = sps.ttest_ind(a, b, equal_var=equal_var)
            d = cohens_d(a, b)
            effect = {"name": "Cohen's d", "value": d}
            label = "Student's t" if equal_var else "Welch's t"
            assumptions = {"normality": _normality_check(np.concatenate([a, b])), "equal_variance": _levene_check([a, b])}
            why = "Two independent groups are compared on a numeric outcome."
        diff = float(np.mean(a) - np.mean(b))
        interpretation = (
            f"'{name_a}' has mean {fmt(float(np.mean(a)))} (n = {len(a):,}) and '{name_b}' "
            f"has mean {fmt(float(np.mean(b)))} (n = {len(b):,}); the difference is {fmt(diff)}. "
            f"{label}: statistic = {stat:.3f}, p = {p:.3g}. "
            + ("The difference is statistically detectable. " if p < alpha else "No statistically detectable difference at this alpha. ")
            + (f"Effect size is {_d_label(effect['value'])}." if effect["name"] == "Cohen's d" else
               f"Rank-biserial correlation = {effect['value']:.3f}." if effect["value"] is not None else "")
        )
        return _result(
            test, float(stat), float(p), alpha, effect,
            {"n_a": len(a), "n_b": len(b), "group_a": name_a, "group_b": name_b,
             "mean_a": float(np.mean(a)), "mean_b": float(np.mean(b)), "difference": diff,
             "median_a": float(np.median(a)), "median_b": float(np.median(b)),
             "why_appropriate": why},
            interpretation,
            assumptions,
        )

    if test in {"anova", "kruskal"}:
        if not measure or not group:
            raise ValueError("A numeric measure and a grouping column are required")
        data = df[[measure, group]].copy()
        data[measure] = pd.to_numeric(data[measure], errors="coerce")
        data = data.dropna()
        groups = [g[measure].values for _, g in data.groupby(data[group].astype(str)) if len(g) >= 2]
        if len(groups) < 2:
            raise ValueError("At least two groups with two observations each are required")
        if test == "anova":
            stat, p = sps.f_oneway(*groups)
            k = len(groups)
            n = sum(len(g) for g in groups)
            ss_between = sum(len(g) * (g.mean() - data[measure].mean()) ** 2 for g in groups)
            ss_total = ((data[measure] - data[measure].mean()) ** 2).sum()
            eta2 = float(ss_between / ss_total) if ss_total else None
            effect = {"name": "Eta squared", "value": eta2}
            assumptions = {
                "normality": _normality_check(np.concatenate(groups)),
                "equal_variance": _levene_check(groups),
            }
            label = "One-way ANOVA"
            why = "Three or more independent groups are compared on a numeric outcome."
        else:
            stat, p = sps.kruskal(*groups)
            n = sum(len(g) for g in groups)
            k = len(groups)
            eps2 = float((stat - k + 1) / (n - k)) if n > k else None
            effect = {"name": "Epsilon squared", "value": eps2}
            assumptions = {"independence": {"test": "design assumption", "assumption_met": None}}
            label = "Kruskal-Wallis"
            why = "A rank-based test is appropriate when the groups are small or non-normal."
        interpretation = (
            f"{label} across {len(groups)} groups (n = {n:,}) gives a statistic of {stat:.3f} with p = {p:.3g}. "
            + ("At least one group mean differs. " if p < alpha else "No statistically detectable difference between groups. ")
            + (f"Effect size ({effect['name']}) = {effect['value']:.3f}." if effect["value"] is not None else "")
            + " Follow up with pairwise comparisons before concluding which groups differ."
        )
        return _result(
            test, float(stat), float(p), alpha, effect,
            {"groups": len(groups), "n": n, "group_means": [float(np.mean(g)) for g in groups],
             "why_appropriate": why},
            interpretation,
            assumptions,
        )

    raise ValueError(f"Unsupported test '{test}'")


def ols_regression(df: pd.DataFrame, target: str, predictors: list[str], include_intercept: bool = True) -> dict[str, Any]:
    import statsmodels.api as sm
    from statsmodels.stats.diagnostic import het_breuschpagan
    from statsmodels.stats.outliers_influence import variance_inflation_factor
    from statsmodels.stats.stattools import durbin_watson

    if target not in df.columns:
        raise ValueError(f"Target '{target}' not found")
    predictors = [p for p in predictors if p in df.columns and p != target]
    if not predictors:
        raise ValueError("Select at least one predictor")

    data = df[[target] + predictors].copy()
    data[target] = pd.to_numeric(data[target], errors="coerce")
    encoded_note = []
    for col in list(predictors):
        if pd.api.types.is_numeric_dtype(data[col]) and not pd.api.types.is_bool_dtype(data[col]):
            data[col] = pd.to_numeric(data[col], errors="coerce")
        else:
            dummies = pd.get_dummies(data[col].astype("string"), prefix=col, drop_first=True, dtype=float)
            if dummies.shape[1] == 0:
                data = data.drop(columns=[col])
                predictors.remove(col)
                continue
            if dummies.shape[1] > 12:
                raise ValueError(f"'{col}' has too many categories for regression ({dummies.shape[1]} levels)")
            data = pd.concat([data.drop(columns=[col]), dummies], axis=1)
            encoded_note.append(f"'{col}' encoded as {dummies.shape[1]} indicator variable(s) (first level as baseline).")

    data = data.dropna()
    if len(data) < max(10, len(predictors) + 3):
        raise ValueError("Not enough complete rows for this regression")
    y = data[target]
    X = data[[c for c in data.columns if c != target]]
    if include_intercept:
        X = sm.add_constant(X)
    model = sm.OLS(y, X).fit()

    vif = []
    if len(X.columns) > (1 if include_intercept else 0):
        design = X.values.astype(float)
        for i, col in enumerate(X.columns):
            if include_intercept and col == "const":
                continue
            try:
                value = float(variance_inflation_factor(design, i))
            except Exception:  # noqa: BLE001
                value = float("nan")
            vif.append({"variable": str(col), "vif": round(value, 3) if np.isfinite(value) else None})

    residuals = model.resid.values
    try:
        bp_stat, bp_p, _, _ = het_breuschpagan(residuals, model.model.exog)
    except Exception:  # noqa: BLE001
        bp_stat, bp_p = float("nan"), float("nan")

    coefs = []
    for name in X.columns:
        coefs.append(
            {
                "variable": str(name),
                "coefficient": float(model.params[name]),
                "std_error": float(model.bse[name]),
                "t_value": float(model.tvalues[name]),
                "p_value": float(model.pvalues[name]),
                "ci_low": float(model.conf_int().loc[name, 0]),
                "ci_high": float(model.conf_int().loc[name, 1]),
                "significant": bool(model.pvalues[name] < 0.05),
            }
        )

    significant = [c for c in coefs if c["significant"] and c["variable"] != "const"]
    high_vif = [v for v in vif if v["vif"] and v["vif"] > 5]
    interp = (
        f"The model explains {model.rsquared:.1%} of the variance in '{target}' "
        f"(adjusted R squared {model.rsquared_adj:.1%}) using {len(predictors)} predictor variable(s) "
        f"across {int(model.nobs):,} complete rows. The overall F test gives F = {model.fvalue:.3f}, "
        f"p = {model.f_pvalue:.3g}, so the model as a whole is "
        f"{'statistically detectable' if model.f_pvalue < 0.05 else 'not statistically detectable'}. "
        + (
            "Significant predictors: "
            + ", ".join(
                f"'{c['variable']}' ({c['coefficient']:+.4g} per unit, p = {c['p_value']:.3g})" for c in significant[:5]
            )
            + ". "
            if significant
            else "No individual predictor is significant at alpha = 0.05. "
        )
        + (f"Warning: {len(high_vif)} predictor(s) have VIF > 5, so coefficient estimates may be unstable. " if high_vif else "")
        + (f"Residual normality is violated (Shapiro-Wilk p = {sps.shapiro(residuals[:5000])[1]:.3g}); inference may be unreliable. "
           if len(residuals) >= 3 and sps.shapiro(residuals[:5000])[1] < 0.05 else "")
        + f"Durbin-Watson = {durbin_watson(residuals):.2f} (about 2 indicates no strong autocorrelation)."
    )
    return to_native(
        {
            "target": target,
            "predictors": [str(c) for c in X.columns if c != "const"],
            "n": int(model.nobs),
            "r_squared": float(model.rsquared),
            "adj_r_squared": float(model.rsquared_adj),
            "f_statistic": float(model.fvalue),
            "f_p_value": float(model.f_pvalue),
            "aic": float(model.aic),
            "coefficients": coefs,
            "vif": vif,
            "diagnostics": {
                "residual_std": float(np.std(residuals, ddof=1)),
                "residual_mean": float(np.mean(residuals)),
                "shapiro_p": float(sps.shapiro(residuals[:5000])[1]) if len(residuals) >= 3 else None,
                "breusch_pagan": {"statistic": float(bp_stat), "p_value": float(bp_p)} if np.isfinite(bp_stat) else None,
                "durbin_watson": float(durbin_watson(residuals)),
                "high_vif": high_vif,
            },
            "residual_plot": {
                "fitted": model.fittedvalues.values[:2000].tolist(),
                "residuals": residuals[:2000].tolist(),
            },
            "encoding_notes": encoded_note,
            "interpretation": interp,
            "limitations": [
                "Coefficients describe conditional associations in this sample, not causal effects.",
                "Omitted variables, measurement error and selection effects can bias estimates.",
                "Predictions outside the observed range of the predictors are extrapolation.",
                "High multicollinearity inflates standard errors and can flip coefficient signs.",
            ],
            "method": "Ordinary least squares via statsmodels",
        }
    )


def confidence_interval_mean(values: np.ndarray, alpha: float = 0.05) -> dict[str, Any]:
    lo, hi = _mean_ci(np.asarray(values, float), alpha)
    return {"mean": float(np.mean(values)), "low": lo, "high": hi, "level": 1 - alpha}
