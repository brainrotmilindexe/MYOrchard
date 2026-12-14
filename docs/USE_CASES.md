# Use cases

Three complete workflows, using features that exist in the deployed product.
Every step names the place in the app or the endpoint involved.

The demonstration dataset is **synthetic**. Numbers quoted below come from that
synthetic data and illustrate the arithmetic; they are not real farm results.

---

## Use case 1 — Agricultural production and profitability

**Dataset.** The built-in synthetic demo: 7 tables (seasons, varieties,
orchard_blocks, buyers, harvest, sales, expenses), 1,075 rows, 15 seasons.

**Question.** How does saleable production per acre vary by variety, and does
that variation hold across seasons?

**Preparation.**
1. Landing → *Explore the demonstration dataset* (`POST /api/datasets/demo`).
2. *Overview* → check the quality score and the detected relationships
   (harvest → varieties, harvest → seasons, sales → buyers).
3. *Data & cleaning* → confirm roles: `harvested_kg` and `saleable_kg` are
   quantities, `acres_allocated` is an area, `price_per_kg` is a price.
   If a role is wrong, set it in *Column meanings*.
4. No cleaning is required for the demo; the quality report shows why
   (no duplicates, no missing required fields).

**Method.**
- *Agriculture* tab → production, yield per acre and hectare, rejection rate,
  revenue per acre, by variety and by season. Each KPI lists its formula and the
  columns used.
- *Statistics* → one-way ANOVA: measure `saleable_kg`, group `variety_id`.
  The module states the hypotheses, runs a Shapiro–Wilk normality check, reports
  F, degrees of freedom, p-value and eta squared (effect size).

**Results.** On the synthetic demo, the ANOVA returns F = 168.9 with p below
1e-80 and eta squared 0.65 — a large share of the variation in saleable kg is
between varieties, in this simulated data.

**Interpretation.** Differences between varieties are large in the demonstration
data. Because the rows are synthetic, this is a demonstration of the calculation,
not a finding about real mango varieties. The normality check on the pooled
residuals fails (p < 0.001), so the result should be read with that violation in
view; the Kruskal–Wallis test is available as the non-parametric alternative.

**Limitations.** The demo is synthetic. ANOVA assumes independent observations;
harvest rows within a season are not strictly independent, which the module
states. Area is allocated per harvest row, so yield per acre is a weighted
aggregate, not a field measurement.

**Report.** *Reports* → **Agricultural report**. Export as PDF or standalone
HTML. The report marks the data as synthetic and includes the formulas and
limitations.

**Reproduce it.** Same steps, same data, same result. No random seed is used for
ANOVA; model runs use seed 42.

---

## Use case 2 — General dataset exploration and statistical comparison

**Dataset.** Any uploaded table. Example: a sales export with columns
`order_date, region, product, qty, unit_price, cost, customer`.

**Question.** Is the average order value different between two regions, and how
large is the difference relative to its uncertainty?

**Preparation.**
1. *Upload a file* → CSV, Excel, JSON or Parquet (up to 10 files).
2. *Overview* → the quality score shows completeness, duplicates and validity
   problems with their inputs.
3. *Data & cleaning* → preview and apply: drop duplicates, fill or drop missing
   values, convert types, normalise category labels. Each step is numbered in
   the lineage log; the raw upload is untouched.
4. Create a derived measure if needed by exporting, editing and re-uploading; the
   app does not execute arbitrary formulas.

**Method.**
- *Explore* → distributions, correlation matrix (Pearson or Spearman), group
  comparison of order value by region, temporal aggregation by month.
- *Statistics* → Welch's t-test (unequal variances) on the revenue measure,
  grouped by region, with effect size and a confidence interval for the
  difference.

**Results.** The test returns the two group means, the difference, its confidence
interval, the test statistic, degrees of freedom, p-value and Cohen's d. The
result is a computed output of the uploaded data.

**Interpretation.** If the interval excludes zero, the difference is unlikely
under the null hypothesis at the chosen alpha. That is a statement about the
data, not proof that region causes the difference. Confounders such as product
mix are not adjusted for by a two-group test.

**Limitations.** Independence is assumed; repeated customers violate it. The
test compares means only. Multiple comparisons across many regions are not
corrected automatically — run one planned comparison, or read the p-values with
that in mind.

**Report.** *Reports* → **Exploratory report** or **Executive report**, with the
method and limitations section included.

---

## Use case 3 — Predictive modelling and forecasting

**Dataset.** The demo `sales` table, or any table with a date column and a
numeric measure.

**Question.** Can monthly revenue be forecast for the next six months, and does
the model beat a naive baseline?

**Preparation.**
1. Load the demo or upload sales data.
2. *Models* → select the `sales` table.
3. Task: **Forecast**. Time column: `invoice_date`. Value column: `revenue`.
   Horizon: 6 periods.

**Method.**
- Algorithms: naive, seasonal naive, moving average, Holt-Winters exponential
  smoothing, ARIMA(1,1,1), gradient boosting on lag features, or *auto* which
  picks by hold-out error.
- The series is aggregated by period and split **chronologically**: the model is
  fitted on earlier periods and scored on the held-out later periods.
- Reported: hold-out error for each candidate, the chosen model, the forecast,
  an interval, and residual diagnostics.
- For regression and classification the same panel reports a naive baseline,
  cross-validation and permutation importance.

**Results.** Model runs are stored with their metrics under the table. The
returned forecast values are computed from the observed series; no score is
pre-set.

**Interpretation.** A forecast is a projection under the assumption that recent
patterns continue. It is not a guaranteed outcome. If the chosen model does not
beat the naive baseline on the holdout, the naive forecast is the honest choice.

**Limitations.** Fewer than about two seasonal cycles of data cannot support
seasonal methods; the module refuses when the series is too short or irregular.
External drivers (weather, demand shocks, policy) are not modelled unless they
are supplied as columns, and even then only as lagged features.

**Report.** *Reports* → **Model evaluation report**, which uses the most recent
stored run and includes the validation scheme and limitations.
