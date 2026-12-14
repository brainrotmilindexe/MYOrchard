# Testing

## How to run

```bash
.venv/bin/python -m pytest          # unit + integration suite
.venv/bin/python -m scripts.smoke   # end-to-end API workflow (77 checks)
cd frontend && npm run typecheck    # strict TypeScript
cd frontend && npm run build        # production build
```

The suite uses a temporary storage directory created in `tests/conftest.py`
before the app is imported, so tests never touch real workspace data and can run
repeatedly.

Upload formats and HTML reports are covered in `tests/test_ingestion_formats.py`:
JSON arrays and column objects, ragged or nested JSON refusal, Parquet round
trips, invalid Parquet refusal, unsupported extensions, every report format, and
the synthetic-data label in exported HTML.

## Verified result at the time of writing

```
99 passed                   # pytest (unit + integration)
77/77 checks passed         # end-to-end API smoke workflow
```

Frontend: `tsc --noEmit` clean, `vite build` succeeds.

### Browser verification

The built application was driven in a real browser against a live server:

* all eleven workspace sections loaded for the demonstration dataset with **zero
  console errors and zero failed network requests**;
* charts rendered (5 Plotly charts on *Explore*, 3 on *Agriculture*, 2 on
  *Business*);
* a hypothesis test ran from the UI (one-way ANOVA, p = 0.849, with assumption
  checks), as did an OLS regression (R² 94.5%, coefficients, residual
  diagnostics) and a random-forest run (held-out R² 0.992, baseline improvement
  91.2%, 5-fold CV R² 0.975, permutation importance);
* a scenario with price +10% produced a recomputed scenario, sensitivity table
  and tornado data;
* a deliberately dirty CSV was uploaded through the file input; the quality
  engine scored it 94/100 and reported the duplicate row, negative quantity,
  missing values and case variants;
* cleaning *preview* returned its row count, and a cleaning POST completed and
  refreshed lineage (the exact before/after effect was not re-inspected in the
  UI after the final rebuild).

Screenshots in `docs/screenshots/` were captured during this pass.

## What is covered

### Statistical correctness (`tests/test_stats.py`, 11 tests)

* one-sample t, Welch/Student t, ANOVA and chi-square statistics are compared
  against direct SciPy calls on the same data;
* effect sizes are checked for sign and plausible magnitude;
* auto-selection picks Welch for two groups and ANOVA for three;
* OLS recovers known coefficients from synthetic data (`y = 4x₁ − 3x₂ + 12`);
* multicollinearity is detected through VIF;
* categorical predictors are encoded and the encoding is reported;
* perfect correlation returns r = 1; Mann-Whitney returns a rank effect size;
* missing target raises an error.

### Machine learning (`tests/test_ml.py`, 13 tests)

* the chronological split never shuffles and respects time order;
* regression beats the mean baseline on linear data;
* training is refused for tiny datasets and constant targets;
* classification learns a separable signal and beats the majority baseline;
* a single-class target is refused;
* clustering recovers three well-separated blobs;
* anomaly detection flags injected multivariate outliers at the injected rows;
* forecasts start strictly after the last observed period and always compare to
  the naive baseline;
* a short series is refused;
* save → load → predict round-trips and reproduces a known linear prediction;
* prediction without required features raises an error.

### Cleaning (`tests/test_cleaning.py`, 12 tests)

Exact expectations for duplicate removal, median imputation, type conversion,
date parsing failures, category normalisation, winsorisation bounds, rename
collisions, whitespace handling, invalid strategies/columns and cell-level diff
previews.

### Quality (`tests/test_quality.py`, 6 tests)

Clean data scores ≥ 95 (grade A); dirty data scores lower with high-severity
issues; the score is recomputable from `weights × components`; broken
relationships reduce the integrity component; grade bands; an empty table scores
0 with an explanatory issue.

### Profiling and roles (`tests/test_profiling.py`, 9 tests)

Role inference for quantity/price/date/customer/crop/area/money; a regression
test that "harvested_kg" is not misread as an area because it contains "ha";
identifier detection requires uniqueness; numeric summaries; missingness and
duplicate counts; case-variant detection; negative-quantity flags; constant
columns; date ranges.

### EDA (`tests/test_eda.py`, 9 tests)

Univariate values match pandas; histogram counts sum to n; categorical
frequencies; correlation matrix matches NumPy; bivariate slope/R²/Spearman;
group totals; temporal growth, peaks and moving average; missingness;
overview suggestion selection; PCA cumulative variance; change-point detection
on a synthetic level shift.

### Simulation (`tests/test_simulate.py`, 8 tests)

Exact multiplicative arithmetic, margin net of adjusted cost, zero assumptions
reproduce the baseline, sensitivity ordering and tornado structure, wastage
factor arithmetic, baseline filtering, impossible metric rejection, and
formula/interpretation population.

### Discoveries (`tests/test_insights.py`, 7 tests)

Ranking is monotonic, every insight carries method/result/interpretation/
limitations, concentration insight equals the independently computed top-1 share,
growth insight equals first-to-last monthly change, ids are unique, measure-less
tables are documented, and quality issues produce insights with the right
severity.

### API integration (`tests/test_api.py`, 9 tests)

One test drives the full workflow over HTTP: upload → profile → paginate/sort/
search → export → mapping override → cleaning preview/apply → lineage → EDA →
statistics → regression → domain availability → discoveries → simulation → model
training → prediction → reports (PDF/XLSX/CSV) → deletion. Separate tests cover:
workspace isolation, upload validation (wrong type, empty, binary), ML refusal
for tiny data, formula-injection refusal, unknown resources, and the demo
dataset's agricultural stack including a 6-period forecast and an agriculture
PDF.

### End-to-end smoke (`scripts/smoke.py`)

77 assertions across the real HTTP surface, including cross-workspace isolation,
unsupported-file handling, and the demo workflow. It prints a pass/fail line per
check and exits non-zero on failure.

## Edge cases explicitly exercised

Empty files, binary payloads, unsupported extensions, empty tables, constant
columns, single-class targets, missing values, invalid dates, duplicate rows,
tiny datasets, short time series, missing target/feature columns, unparseable
formula input, cross-workspace access, and metrics that cannot be computed.

## What is *not* tested

* **Exhaustive browser interaction.** The browser pass above covered loading,
  the main analytical runs and uploads, but it is not an automated end-to-end
  suite. Report downloads, cleaning apply/reset and model prediction were not
  clicked through in the final UI; they are covered by pytest and the smoke
  workflow instead. Layout at phone widths and keyboard-only navigation were
  not audited.
* **Load and concurrency testing.** The documented limits are enforced in code
  but were not benchmarked under parallel load on this machine.
* **Excel `.xls` parsing.** The code path exists (via `xlrd`) but the test
  fixtures use CSV; only the CSV and XLSX paths are exercised.
* **Exhaustive statistical validation** against an external statistics package.
  Key results are cross-checked against SciPy directly, which is the same library
  the engine uses, so this validates wiring and interpretation rather than
  independently re-deriving the algorithms.
* **Visual regression / accessibility audits.**
