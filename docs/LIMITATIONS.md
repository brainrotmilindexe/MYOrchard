# Known limitations

These are deliberate, documented boundaries — not promises of unlimited
capability. Where a capability could not be implemented reliably, it is omitted
rather than faked.

## Resource limits

| Limit | Default | Configuration |
| --- | --- | --- |
| Upload size per file | 100 MB | `MYORCHARD_MAX_UPLOAD_MB` |
| Rows per table | 2,000,000 | `MYORCHARD_MAX_ROWS` |
| Columns per table | 300 | `config.py` |
| Files per upload | 10 | `api/datasets.py` |
| Table page size | 500 rows | `MYORCHARD` defaults |
| Correlation columns | 40 | `config.py` |
| PCA inputs | 20 | `api/analytics.py` |
| Prediction batch | 500 records | `api/models.py` |
| Chart points | 2,000 (sampled) | services |

Ingestion is chunk-capable for CSV parsing but profiling and cleaning operate on
the table in memory. A 2-million-row table will need several gigabytes of RAM;
the practical limit on a small VM is much lower. There is no streaming or
out-of-core processing pipeline.

## Analytical limitations

* **Association is not causation.** No causal inference, instrumental variables,
  difference-in-differences or propensity scoring is implemented. Every
  interpretation says so.
* **Discovery is rule-based.** The engine cannot propose questions outside its
  rule set, and thresholds (e.g. |r| ≥ 0.45) are heuristics chosen for relevance,
  not derivations.
* **Outliers are never removed automatically.** Users must choose winsorisation
  or a manual rule; the platform does not decide what is an error.
* **Missing-data handling** is mechanical (drop, fill with a summary statistic,
  forward/backward fill). Multiple imputation and model-based imputation are not
  implemented.
* **Statistical tests** cover the common parametric and non-parametric cases.
  Paired tests are exposed in the engine and API but the UI does not yet offer a
  pair-matching builder, so they require an API call.
* **Power analysis** is not implemented; sample-size planning is not supported.
* **Time series** uses additive decomposition and a fixed seasonal period of 12
  for monthly data. Multiplicative decomposition, ARIMA order search and
  state-space models are not included.
* **Mixed models, survival analysis, SEM, Bayesian inference** are out of scope.
* **Excel support** is limited to tabular sheets; merged cells, multi-row headers
  and named ranges are not interpreted. `.xls` reading depends on `xlrd` and is
  untested in CI.
* **JSON must be tabular.** Arrays of objects, one object, or equal-length
  columns are accepted. Nested objects are refused rather than silently
  flattened. Parquet is read fully into memory; there is no out-of-core path.
* **Automatic table joins** are not performed. Relationships are suggested and
  shown; cross-table analytics (harvest × sales) currently require a prepared
  joined file rather than an in-app join builder.
* **Break-even analysis** requires an explicit fixed/variable cost split; without
  it the platform states that break-even cannot be computed.
* **Customer lifetime value** is not projected. Only observed revenue to date is
  reported.
* **Currency and units** are not converted. Monetary and mass units are taken as
  given; mixing currencies in one column will silently mix them in totals.
* **No Monte Carlo simulation.** The scenario lab is deterministic arithmetic on
  observed totals. Probabilistic simulation with distributions is not built.
* **No optimisation solver.** Linear programming, resource allocation and profit
  maximisation under constraints are not implemented.
* **No multiple-comparison correction or bootstrap intervals.** Effect sizes and
  single-test confidence intervals are provided instead.
* **No bootstrap, power analysis or missing-data imputation models.**

## Platform limitations

* **Single node, SQLite metadata.** Concurrent writers may contend. There is no
  job queue: long model fits or report generations block that request (the UI
  shows a loading state) and the HTTP server's worker is occupied.
* **No background processing or progress events.** Long operations cannot be
  cancelled from the UI.
* **No multi-user accounts.** Workspace-key isolation only (see `SECURITY.md`).
* **No scheduled refreshes or live data connections.** Data arrives by upload.
* **No real-time collaboration, comments or sharing.** A dataset belongs to one
  workspace key.
* **Model artifacts use `pickle`** rather than a portable format; artifacts are
  not portable across Python/library versions.
* **No PDF chart library.** PDF reports include summary bar charts drawn with
  reportlab plus full tables; the richer interactive charts remain in the app.
* **Frontend bundle** includes the full Plotly bundle (~1.4 MB minified). No
  code-splitting has been applied yet.
* **Accessibility** has been considered (contrast, focus styles, semantic
  tables, labelled controls) but not audited with assistive technology.

## Verification honesty

* Unit and integration tests cover the analytics and the API (99 tests) and an
  end-to-end smoke script covers the HTTP workflow (77 checks).
* The user interface is type-checked and builds, but **no automated browser test
  clicks through it**. Treat visual/interaction polish as needing human review.
* Performance under concurrent load was not benchmarked. The claimed limits are
  enforced by code, not proven by measurement.
* Synthetic demonstration findings are illustrative only and must not be read as
  real agricultural or commercial observations.
