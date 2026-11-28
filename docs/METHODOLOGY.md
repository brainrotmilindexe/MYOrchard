# Analytical methodology

Every number the platform displays is computed by the code documented here. No
figure is produced by a language model, and prose is generated from the
computed values, not invented around them. Methods were chosen for
appropriateness, not novelty: a simpler method used correctly beats a complex
one used carelessly.

## 1. Profiling

For each column:

* missing count and percentage; distinct count; unique ratio; constant flag;
* numeric: mean, median, mode, variance, SD, min/max, quartiles, P5/P95, IQR,
  skewness, kurtosis, zeros, negatives, IQR outlier count and fences;
* categorical: frequency table (top 10), entropy in bits, singleton count;
* consistency: leading/trailing whitespace, case-only variants, numeric strings
  mixed with text;
* date ranges for datetime-like columns.

IQR outliers use `Q1 − 1.5·IQR` and `Q3 + 1.5·IQR`. They are **flagged for
investigation**, never removed automatically: an extreme value may be a record
harvest, a bulk order or a data-entry error, and only a human can decide which.

## 2. Data-quality score

```
score = 100 × ( 0.30·completeness + 0.20·validity + 0.15·uniqueness
              + 0.15·consistency + 0.10·coverage  + 0.10·integrity )
```

| Component | Definition |
| --- | --- |
| completeness | `1 − mean(missing rate across columns)` |
| validity | `1 − failed checks / applicable checks` (date parse failures, negative quantities in non-negative roles) |
| uniqueness | `1 − duplicate row percentage` |
| consistency | `1 − inconsistent columns / columns` |
| coverage | populated columns / columns (0 if the table has no rows) |
| integrity | fraction of detected relationships with ≤ 1% orphan keys |

Grades: A ≥ 90, B ≥ 80, C ≥ 70, D ≥ 60, E otherwise. The API returns the
component values, weights and raw inputs so the score can be recomputed by hand.

## 3. Exploratory analysis

* **Univariate**: descriptive statistics plus distribution shape (skew bands at
  0.5 and 1) and coefficient of variation. Interpretation is generated from the
  computed values.
* **Bivariate**: Pearson *r* with a p-value, Spearman ρ, OLS slope/intercept and
  R². Strength bands: |r| ≥ 0.7 very strong, ≥ 0.5 strong, ≥ 0.3 moderate,
  ≥ 0.1 weak, otherwise negligible.
* **Correlation matrix**: pairwise-complete Pearson or Spearman; lists the
  strongest pairs and flags any |r| ≥ 0.8 as a multicollinearity warning.
* **PCA**: standardised inputs, explained-variance ratios, loadings, cumulative
  variance. Components are linear combinations, not business quantities.
* **Temporal**: resampling (D/W/ME/QE/YE) with sum or mean, moving average,
  first-to-last change, volatility (SD of period-over-period changes), lag-1
  autocorrelation, month-of-year index (mean ÷ overall mean × 100) and additive
  decomposition when ≥ 24 monthly points exist. Change points are a screening
  heuristic comparing 3-period means either side of each split — not a formal
  structural-break test.

## 4. Statistical tests

| Test | Use | Effect size |
| --- | --- | --- |
| One-sample t | mean vs hypothesised value | Cohen's *d* |
| Student t | two groups, equal variances assumed | Cohen's *d* |
| Welch t | two groups, unequal variances | Cohen's *d* |
| Paired t | matched pairs | Cohen's *d* (paired) |
| Mann-Whitney U | two independent groups, non-normal/ordinal | rank-biserial *r* |
| Wilcoxon signed-rank | paired, non-normal | rank-biserial *r* |
| One-way ANOVA | ≥ 3 group means | η² |
| Kruskal-Wallis | ≥ 3 groups, non-parametric | ε² |
| Chi-square | two categorical variables | Cramér's *V* |
| Correlation test | linear association | *r*, *r*² |

Assumption checks: Shapiro-Wilk for n ≤ 5,000 (skewness heuristic above that),
Levene (median-centred) for variance homogeneity, expected-count adequacy for
chi-square. A failed assumption is reported, not hidden; the interpretation
notes the consequence.

Auto-selection: a grouping column with two levels → Welch t; more than two →
ANOVA; numeric only → one-sample t; categorical pair → chi-square.

Reporting rules:

* the p-value is described as evidence against the null, never as the
  probability that the null is true;
* statistical significance is explicitly separated from practical importance;
* causal language is never used for observational comparisons.

## 5. Regression

Ordinary least squares via `statsmodels`. Categorical predictors are expanded
to indicator variables with the first level as baseline (recorded in the
response). Outputs: coefficients with standard errors, t values, p values and
95% confidence intervals; R², adjusted R², F and its p-value; VIF per term
(> 5 flagged); residual SD, Shapiro-Wilk on residuals, Breusch-Pagan for
heteroscedasticity and Durbin-Watson for autocorrelation; a fitted-vs-residual
plot payload. Rows with missing values in any used column are dropped and the
retained n is reported.

## 6. Agricultural analytics

Enabled only with a production-type quantity **and** agricultural context.

| Metric | Formula | Requires |
| --- | --- | --- |
| Total production | Σ production | production field |
| Saleable output | Σ saleable | saleable field |
| Rejection rate | rejected ÷ production | rejection field |
| Harvest efficiency | saleable ÷ production | saleable field |
| Yield per acre | saleable (or production) ÷ area | area field |
| Yield per hectare | yield per acre ÷ 0.404686 | area field |
| Yield per tree | output ÷ tree count | tree field |
| Revenue per kg / acre | revenue ÷ saleable / area | revenue + fields |

Area units are inferred from the column name/unit; conversions are printed.
Block and variety comparisons are descriptive unless a test is run on the
Statistics page. Missing denominators are omitted with an explanation.

## 7. Commercial analytics

| Metric | Formula |
| --- | --- |
| Revenue | Σ revenue, or Σ(price × quantity) when derived (labelled) |
| Realised price | weighted mean price over quantity |
| Gross margin | revenue − cost |
| Margin % | (revenue − cost) ÷ revenue |
| Collection rate | Σ collected ÷ revenue |
| Revenue change | (last period − first period) ÷ first period |
| Implied price change | (revenue/qty last) ÷ (revenue/qty first) − 1 |
| Top-1 / Top-5 share | largest customer revenue ÷ total, five largest ÷ total |
| HHI | Σ (customer share)², with effective count = 1/HHI |
| Inventory turnover | units sold ÷ average on-hand units |

Net profit is not claimed: overheads, tax, financing and depreciation are
generally absent. Break-even requires an explicit fixed/variable cost split and
is otherwise refused. Customer value is reported as observed revenue to date,
never as a projected lifetime value.

## 8. Discovery engine

Candidate questions are generated from detected roles and computed results.
Each candidate must pass a materiality threshold (e.g. |r| ≥ 0.45, top-1 share
matters, high-severity quality issue) and is scored:

```
score = 100 × (0.50·magnitude + 0.25·data_sufficiency + 0.25·relevance)
```

with all three inputs normalised to [0,1]. Candidates are de-duplicated by id
and sorted descending. Each carries its question, variables, method, numeric
result, chart payload, interpretation, confidence and limitations. The engine is
deterministic and rule-based, so it cannot propose a question outside its rules —
a documented limitation.

## 9. Simulation

Deterministic arithmetic on the observed baseline:

```
scenario_revenue = revenue × (1 + price%) × (1 + volume%) × saleable_factor
saleable_factor  = (1 − new_wastage) ÷ (1 − baseline_wastage)
scenario_cost    = cost × (1 + cost%)
metric           = revenue (or revenue − cost, or yield × factors)
```

Sensitivity varies one lever at a time across −20% … +20% with the others held
at the user's values; the swing is the difference between the +20% and −20%
outcomes. The simulation does not estimate demand elasticities and says so.

## 10. Forecasting

Series are aggregated from a date column at monthly frequency (sum or mean).
Validation holds out the final *h* periods (never shuffled). Candidate methods:
naive, seasonal naive, 3-period moving average, Holt-Winters exponential
smoothing, ARIMA(1,1,1) and a gradient-boosting model on lagged values built
only from the past. All are scored on the same hold-out; the best by RMSE is
selected unless the user chooses one. The forward forecast refits the chosen
method on the full series. Bands are ±1.96 × residual SD and are labelled
approximate. A model that cannot beat the naive baseline is reported as such.

## 11. Reporting

Reports recompute every figure from the current cleaned data at export time,
then render: title block with provenance, KPI tables with calculation bases,
summary charts, ranked insights with limitations, quality sections, model
evaluation where relevant, and a methodology/limitations section. Synthetic
datasets are labelled synthetic in the report itself.
