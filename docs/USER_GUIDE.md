# User guide

MYOrchard turns a table of data into profiles, quality checks, statistics,
models, simulations and reports. Every number is computed from the data you
load; nothing is a canned example.

## Getting started

1. Open the live app (https://myorchard.onrender.com) or your own deployment.
2. Press **Explore the demonstration dataset** to load the synthetic mango
   dataset (7 tables, 15 seasons). Or drop CSV, Excel, JSON or Parquet files.
3. The workspace opens on **Overview**.

A private workspace key is created in your browser and sent with every request.
It separates your datasets from other browsers. It is not a login: clearing
browser storage creates a new, empty workspace. See `SECURITY.md`.

## Uploading data

- Formats: `.csv`, `.xlsx`, `.xls`, `.xlsm`, `.json`, `.parquet`.
- Up to 10 files at once; each file becomes a table. Each worksheet in a
  workbook becomes its own table.
- JSON must be an array of objects, one object, or an object of equal-length
  columns. Nested objects are not flattened.
- Limits: 100 MB per file, 2,000,000 rows and 300 columns per table.
- Column names are normalised (spaces become underscores, duplicates suffixed).
  The original uploaded values are kept unchanged in `raw.parquet`.

## Column meanings

MYOrchard infers a type and a semantic role for every column (identifier, date,
measure, money, price, quantity, area, yield, cost, category, and so on).
Correct a role in **Data & cleaning → Column meanings** when the guess is wrong.
Agriculture and commercial modules activate only when the required roles exist.

## Data & cleaning

Operations: drop duplicates, fill or drop missing values, convert type,
normalise categories, clip outliers, rename, strip whitespace, parse dates, reset
the table. Every operation can be previewed. Applied operations are numbered in
the lineage log and can be exported.

Cleaning writes a new `clean.parquet`; the raw data is never modified. A reset
returns to the original upload while keeping the audit history.

## Quality

Each table scores 0–100 from six weighted components: completeness (0.30),
validity (0.20), uniqueness (0.15), consistency (0.15), coverage (0.10) and
integrity (0.10). Every component input and flagged issue is shown. The score is
a heuristic, not a certification.

## Explore (EDA)

Overview, distributions, correlations (Pearson or Spearman), bivariate plots,
group comparisons, temporal aggregation and PCA. Charts are drawn by Plotly from
the returned numbers.

## Statistics

Tests: one-sample t, Student two-sample t, Welch t, paired t, one-way ANOVA,
chi-square, Mann–Whitney U, Wilcoxon signed-rank, Kruskal–Wallis, and correlation
with a regression option. Each result reports the question, hypotheses,
assumptions and any violations, sample size, statistic, degrees of freedom,
p-value, effect size, interpretation and limitations.

`auto` chooses a test from the data shape (numeric + group → ANOVA or t-test;
two numeric → correlation; two categorical → chi-square). Linear regression is
available separately with coefficients, standard errors, confidence intervals,
R² and residual diagnostics.

## Agriculture

Activates when a production quantity and supporting fields exist: production by
season, variety and block, yield per acre and hectare, rejection rate, price per
kg, revenue per acre, and season-over-season change. Each KPI shows its formula
and the detected columns.

## Business

Revenue, cost, margin, average price, product mix, customer concentration and
monthly trend, with explicit calculation basis. Revenue is derived from price ×
quantity only when both roles exist.

## Discoveries

Rule-based questions computed from the tables present (trends, concentration,
relationships, data-quality flags). Every item shows the method, supporting
numbers, a score and limitations. These are leads for investigation, not
conclusions.

## Models

Tasks: regression, classification, clustering, anomaly detection and forecast.
Regression and classification use a held-out test set (chronological when a time
column is chosen), cross-validation, permutation importance and a naive
baseline. Forecasting offers naive, seasonal naive, moving average, Holt-Winters,
ARIMA(1,1,1) and gradient boosting on lags, evaluated against a holdout period
with forecast intervals. Runs are stored with metrics and can be exported for
batch prediction. Models refuse to train when the data cannot support the task.

## Simulate

Change price, volume, cost and wastage by a percentage and see the effect on
revenue, gross margin or yield. A tornado chart ranks the levers. Results are
deterministic arithmetic on observed totals and are labelled as hypothetical.

## Reports

Executive, data-quality, exploratory, agricultural, commercial, insights and
model reports as PDF, standalone HTML, multi-sheet Excel, CSV or JSON. Every
figure is recomputed at export time. Exports are listed under **Recent exports**
and stored in the workspace storage.
