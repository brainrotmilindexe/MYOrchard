# Analytical trust

How MYOrchard keeps results inspectable, and what evidence exists for each
control. Claims here match the code; file paths make them checkable.

## 1. Calculations are code, not language-model output

Every number returned by the API is produced by Python: pandas, NumPy, SciPy,
statsmodels, scikit-learn. No language model computes a statistic, metric or
forecast anywhere in the system. There is no AI endpoint in the current build;
see the AI section below for the intended role.

Evidence: `backend/app/services/` — `stats.py`, `eda.py`, `agri.py`,
`business.py`, `ml.py`, `simulate.py`, `quality.py`, `insights.py`.

## 2. Formulas are documented and returned with results

- Quality score: `100 × (0.30 completeness + 0.20 validity + 0.15 uniqueness +
  0.15 consistency + 0.10 coverage + 0.10 integrity)`. Components and weights are
  returned by `/api/datasets/{id}/quality`.
- Yield per area: total output ÷ total area, with acre → hectare conversion
  exposed in `/api/meta`.
- Revenue: observed revenue column, or price × quantity only when both roles
  exist; the derivation is stated in the response.
- Margin: revenue − cost, when both exist.
- Scenario arithmetic: baseline totals × stated assumption factors; the formula
  with the actual numbers is returned in `formula` (`services/simulate.py`).
- Effect sizes: Cohen's d for t-tests, eta squared for ANOVA, Cramér's V for
  chi-square, rank-biserial where applicable (`services/stats.py`).

`docs/METHODOLOGY.md` holds the full method reference.

## 3. Assumptions are checked, not assumed

Each test runs its own checks and reports them: Shapiro–Wilk (or a skew rule for
large samples) for normality, Levene for equal variances, expected-count rules
for chi-square, minimum group sizes for non-parametric tests. When an assumption
fails, the response says so and names the alternative (for example Kruskal–Wallis
instead of ANOVA). The test is not silently switched.

Evidence: `services/stats.py` assumption blocks; `tests/test_stats.py` compares
statistics and p-values against SciPy on known data.

## 4. Method selection is explicit

`test: "auto"` chooses from the data shape only: numeric + group with 2 levels →
t-test; 3+ levels → ANOVA; two numeric → correlation; two categorical →
chi-square. The chosen test and the reason are returned. A named test always runs
that test, or refuses with a message explaining what is missing.

## 5. Data quality is measured before analysis

Profiling records dtype, role, missing percentage, distinct values, duplicates,
outliers and consistency checks per column. The quality score exposes each
component input. Quality is a heuristic, and it is labelled as one.

Evidence: `services/profiling.py`, `services/quality.py`,
`tests/test_profiling.py`, `tests/test_quality.py`.

## 6. Missing values are never silently imputed

Nothing is filled automatically. The user chooses fill, drop, forward/backward
fill or type conversion; each is previewable and recorded with its parameters and
affected row count. Model pipelines impute inside the pipeline (median for
numeric, a `missing` category), which keeps the transformation inside the fitted
object and avoids leakage.

Evidence: `services/cleaning.py`, `services/ml.py` (`build_preprocessor`).

## 7. Models are validated against held-out data and a baseline

- Regression and classification: held-out test set; chronological split when a
  time column is given; five-fold cross-validation on the training portion;
  naive baseline comparison; permutation importance on the held-out set.
- Leakage checks reported with each run: target-derived columns excluded, the
  split scheme stated, time-aware ordering enforced.
- Forecasting: the series is split chronologically; candidate models are scored
  on the holdout; naive and seasonal-naive baselines are included.
- Clustering: silhouette and Davies–Bouldin scores with cluster sizes and
  profiles.

Evidence: `services/ml.py`, `tests/test_ml.py` (separation, leakage, metric
agreement, reproducibility with seed 42).

## 8. Reproducibility

- Random seeds are fixed (`settings.random_state = 42`) for splits, forests and
  clustering.
- Model runs store table, task, target, features, algorithm, validation scheme,
  metrics and diagnostics.json format in SQLite.
- Cleaning steps store operation, parameters, sequence and rows affected.
- Reports are rebuilt from the current cleaned data at export time; no cached
  figure is embedded.
- The same inputs produce the same outputs; the test suite asserts this for
  models and statistics.

## 9. Dataset versions

The store keeps the original upload (`raw.parquet`) and the current cleaned data
(`clean.parquet`) for each table. Cleaning history records how the second was
derived, and `reset_table` returns to the raw version while keeping the log.
There is no multi-version snapshot history beyond raw and clean; this is a stated
limitation, not a claimed feature.

## 10. Experiment configuration

`ModelRun` and `AnalysisRun` rows record what was run, with which columns, which
parameters, which metrics and when. This is single-workspace experiment tracking;
there are no named projects, tags or cross-dataset comparisons.

## 11. Uncertainty is shown where the method provides it

- Confidence intervals for a mean and for OLS coefficients.
- Confidence interval for a difference in means in two-group tests.
- Forecast intervals from the fitted model.
- Holdout error rather than a single point estimate.
- Explicit "hypothetical" labelling for scenarios and "uncertain" wording for
  forecasts.

There is no bootstrap module and no power analysis; both are listed as deferred in
`ROADMAP.md`.

## 12. Refusal instead of fabrication

Modules return a message, not a guess, when required fields are absent: a
commercial analysis without revenue or price × quantity, an agricultural analysis
without a production quantity, a model with too few rows, a constant target, a
forecast series that is too short, or JSON with a non-tabular shape. `tests/`
covers the refusal paths.

## 13. Evidence: the test suite

99 tests cover statistical agreement with SciPy, cleaning effects, quality
components, relations, agricultural and commercial arithmetic, model separations
and metrics, simulation arithmetic, ingestion formats, HTML reports and the API
contract. See `TESTING.md` for what is and is not covered.

## Where AI fits

AI is a useful assistant for explanation, drafting and critique. In MYOrchard:

- Deterministic services own every calculation.
- An AI layer may summarise or explain returned results, and must quote them.
- An AI layer may not invent a statistic, a metric, a dataset or a citation.
- No AI feature exists in the current build, and no paid AI API is required.

If a summary feature is added, it will receive only the already-computed result
object and will be labelled as a summary. Any future implementation will be
documented here before it is announced as available.
