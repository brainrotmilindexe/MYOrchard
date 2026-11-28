# Changelog

## 2.0.0 — full rebuild

A ground-up redevelopment of the original single-script mango portfolio project
into a working analytics platform. The original repository's 7-table synthetic
mango dataset (15 seasons, 2011-12 to 2025-26) is preserved as the demonstration
environment, with an expanded data dictionary.

### Added

* **Universal ingestion** — CSV/XLSX/XLS, multiple files, multi-sheet workbooks,
  type inference, semantic role detection, duplicate and key discovery,
  cross-table relationship suggestions.
* **Data-quality engine** — weighted six-component score with exposed formula,
  inputs and per-table issue lists.
* **Cleaning with lineage** — nine documented operations plus reset, preview
  with cell-level before/after, ordered processing history, immutable raw data.
* **EDA engine** — univariate, bivariate, correlation matrix, group comparison,
  temporal aggregation with seasonality and change points, PCA, missingness.
* **Statistical engine** — ten tests with assumption checks, effect sizes,
  confidence intervals and plain-language interpretation; OLS with VIF,
  Breusch-Pagan, Durbin-Watson and residual plots.
* **Agricultural analytics** — production, saleable output, rejection rate,
  yield per acre/hectare/tree, variety and block performance, seasonality,
  financial linkage. Activates only with agricultural context.
* **Commercial analytics** — revenue (including derived), realised price, gross
  margin, discounts, collection rate, product performance, customer
  concentration (HHI), growth decomposition, inventory turnover.
* **Discovery engine** — ranked, rule-based analytical questions with method,
  numbers, chart data, confidence and limitations.
* **Machine learning** — regression, classification, clustering, anomaly
  detection and forecasting with hold-out and time-aware validation, baselines,
  cross-validation, permutation importance, partial dependence and leakage
  checks; persisted models with a prediction endpoint.
* **Scenario simulation** — transparent price/volume/cost/wastage levers,
  sensitivity sweep, tornado view, explicit hypothetical framing.
* **Reports** — executive, quality, EDA, agricultural, commercial, insights and
  model reports as PDF, multi-sheet Excel, CSV or JSON; recomputed at export.
* **React/TypeScript interface** — landing page, dataset workspace with eleven
  sections, interactive Plotly charts, mapping and cleaning panels, model
  playground, report centre.
* **Testing** — 84 pytest unit/integration tests plus a 77-check end-to-end API
  smoke workflow.
* **Documentation** — architecture, API, data dictionary, methodology, models,
  testing, security, limitations and this changelog.

### Changed

* The repository is now an application (FastAPI + React) rather than a script
  producing CSVs and a Power BI guide.
* Metrics are computed by the platform for arbitrary user data, not for one
  hardcoded dataset.
* The previous `src/run_project.py` flow, Power BI build guide and static outputs
  were replaced; the original data files and archived documentation were
  retained under `data/sample/original/` and `docs/archive/`.

### Removed

* Generated CSV outputs, `__pycache__`, and the single-dataset analysis script.

### Known limitations at release

See `docs/LIMITATIONS.md`. Notably: no cross-table join builder, no accounts or
public-internet hardening, no automated browser tests, and rule-based (not
generative) discovery.
