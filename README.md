# MYOrchard

**A working analytics platform for agricultural and commercial data.**

[**Open the live application →**](https://myorchard.onrender.com)

Upload a spreadsheet and MYOrchard profiles every column, scores data quality,
cleans with a recorded audit trail, runs exploratory and statistical analysis,
builds and validates predictive models, simulates scenarios, and exports PDF,
HTML, Excel, CSV and JSON reports — all computed by real analytical code on your data.

Live at **https://myorchard.onrender.com** (synthetic demonstration data; free
instance, so the first visit after a pause takes up to a minute).

The repository began as a single-dataset mango portfolio project. It has been
rebuilt into an application: a FastAPI backend, a React/TypeScript interface, a
test suite and documented methodology. The original 15-season, 7-table
synthetic mango dataset is preserved as the demonstration environment.

![Dataset overview](docs/screenshots/02-overview.png)

## Why MYOrchard exists

> Analysis is not just about getting an answer. It is about understanding,
> verifying and reproducing how that answer was obtained.

Most analytical questions cross several tools: data in a spreadsheet, cleaning by
hand, a statistic in a script, a model in a notebook, a chart in a dashboard and a
write-up in a document. Each tool is good at its job. The joins between them are
where the record is lost: which rows were removed, which test was used, which
model version produced the number.

MYOrchard keeps the steps and the results in one workspace on one dataset. It is
not a claim of better algorithms — the calculations use SciPy, statsmodels and
scikit-learn. And it is not a replacement for Python, R, a BI platform, a
spreadsheet or an AI assistant. The proposition is the **workflow and the
record**.

**Problem it addresses.** Scattered analysis is hard to audit, hard to repeat and
easy to misstate. Cleaning decisions disappear, model scores are reported without
a baseline, forecasts are presented without uncertainty, and old results cannot
be rebuilt. See [PROBLEM_STATEMENT.md](docs/PROBLEM_STATEMENT.md).

**Who it is for.** Orchard, farm and agribusiness managers working from their own
records; analysts and students who need a structured path from a raw table to a
defensible result; reviewers who must see how a number was produced.

**What it does not replace.** Custom research code in Python or R, organization-wide
dashboards across many sources, data entry in a spreadsheet, or specialised
statistical packages for procedures not implemented here. See
[COMPETITIVE_POSITIONING.md](docs/COMPETITIVE_POSITIONING.md).

**What is genuinely different.** Raw uploads kept intact; cleaning steps numbered,
parameterised and reversible; statistics returned with assumptions and effect
sizes; models scored against a naive baseline with leakage checks; domain modules
that refuse when required roles are missing; reports rebuilt at export time.
Every claim is backed by the implementation — see
[ANALYTICAL_TRUST.md](docs/ANALYTICAL_TRUST.md) and the test suite.

**Complete workflows.** Three end-to-end walkthroughs (production profitability,
general statistical comparison, forecasting) are in
[USE_CASES.md](docs/USE_CASES.md).

## Contents

- [What it does](#what-it-does)
- [Why MYOrchard exists](#why-myorchard-exists)
- [Quick start](#quick-start)
- [Deployment](#deployment)
- [How to use it](#how-to-use-it)
- [Screenshots](#screenshots)
- [Architecture](#architecture)
- [Datasets](#datasets)
- [What is verified](#what-is-verified)
- [Limitations](#limitations)
- [Documentation](#documentation)

## What it does

| Capability | What actually happens |
| --- | --- |
| **Ingest** | CSV, XLSX, XLS, JSON, Parquet. Multiple files become related tables. Type inference, semantic roles, key and relationship discovery. |
| **Profile** | Per-column types, distributions, missingness, duplicates, case variants, constants, date ranges, negative quantities. |
| **Quality score** | Weighted six-component score with the formula, raw inputs and every issue exposed, so it can be recomputed by hand. |
| **Clean** | Nine documented operations with preview, cell-level before/after, ordered lineage and reset to the immutable original. |
| **Explore** | Univariate statistics, histograms, correlation matrices, bivariate fits, group comparisons, temporal aggregation, seasonality, change points, PCA. |
| **Statistics** | Ten hypothesis tests with assumption checks, effect sizes, confidence intervals; OLS with VIF, Breusch-Pagan, Durbin-Watson and residual plots. |
| **Agriculture** | Production, saleable output, rejection rate, yield per acre/hectare/tree, variety and block performance, seasonality, financial linkage. |
| **Business** | Revenue (including derived), realised price, gross margin, discounts, collection, product and customer performance, HHI concentration, growth decomposition, inventory turnover. |
| **Discoveries** | Ranked, rule-based analytical questions with the method used, the numbers, chart data, confidence and limitations. |
| **Modelling** | Regression, classification, clustering, anomaly detection and forecasting with hold-out and time-aware validation, baselines, cross-validation, permutation importance, partial dependence and leakage checks. |
| **Simulation** | Price, volume, cost and wastage levers with sensitivity sweep and tornado view — deterministic arithmetic, clearly labelled hypothetical. |
| **Reports** | Executive, quality, EDA, agricultural, commercial, insights and model reports as PDF, standalone HTML, multi-sheet Excel, CSV or JSON. |

Every module refuses when the required fields are absent and says which fields it
needs. Nothing is fabricated to make a chart appear.

## Quick start

Requirements: Python 3.11+ and Node 18+.

```bash
git clone https://github.com/brainrotmilindexe/MYOrchard.git
cd MYOrchard

python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

cd frontend && npm install && npm run build && cd ..

.venv/bin/python -m uvicorn backend.app.main:app --host 0.0.0.0 --port 3000
```

Open **http://localhost:3000**. Or use the Makefile:

```bash
make install-dev   # venv + Python and Node dependencies
make build         # build the React app into frontend/dist
make serve         # serve API + UI on port 3000
```

`make dev` runs the API with reload on port 8000 (run `npm run dev` in
`frontend/` for a Vite dev server that proxies to it).

The application needs no accounts, API keys or external services. Data is stored
under `storage/` on the machine running it.

## Deployment

A public instance runs at **https://myorchard.onrender.com** with the
demonstration dataset enabled.

It is a Render web service built from the `Dockerfile` in this repository. The
image builds the React app, installs the Python dependencies, and serves the API
and the UI from one port.

To deploy your own copy:

1. Fork this repository, or push it to your own GitHub account.
2. In Render, choose **New → Web Service** and select the repository.
3. Set **Language** to `Docker`. Render finds `./Dockerfile` automatically.
4. Set **Health Check Path** to `/api/health`.
5. Choose the **Free** instance type and deploy.

No environment variables or secrets are required. Optional settings:
`MYORCHARD_STORAGE_DIR` (data directory), `MYORCHARD_MAX_UPLOAD_MB`,
`MYORCHARD_MAX_ROWS`. `PORT` is set by the host and read at start-up.

Pushes to `main` redeploy the service automatically.

**Free-plan limits.** The instance sleeps after 15 minutes without traffic, so
the first visit after a pause waits 30–60 seconds. The disk is temporary: on
restart or redeploy, uploaded datasets and model runs are lost. The bundled
demonstration dataset is not lost — press *Explore the demonstration dataset*
to install it again. Free instances have 512 MB of memory, which is enough for
the demonstration data and moderate uploads within the limits in
[LIMITATIONS.md](docs/LIMITATIONS.md).

## How to use it

1. **Start with data.** Click *Explore the demonstration dataset* to load the
   preserved mango example, or drop up to ten CSV, Excel, JSON or Parquet files. Each file becomes
   a table; worksheets in a workbook become separate tables.
2. **Check the profile and quality.** Column types and semantic roles are
   inferred. Correct any role in *Data & cleaning → Column meanings*; the
   analyses adapt to the roles you set.
3. **Clean if needed.** Choose an operation, preview the effect, apply it. Every
   application is numbered and listed in the table's lineage.
4. **Analyse.** *Explore* and *Statistics* work on any table.
   *Agriculture* and *Business* activate only when the relevant fields exist —
   e.g. agricultural analytics need a production quantity plus area, crop,
   block or season context.
5. **Review discoveries.** The *Discoveries* section ranks candidate questions
   computed from the data present.
6. **Model.** Pick a table, task, target and features. Runs report held-out
   metrics against a naive baseline, cross-validation, permutation importance and
   limitations. Models can be saved and used for batch prediction.
7. **Simulate and export.** Scenario results are labelled hypothetical. Reports
   recompute their numbers at export time.

Workspace isolation uses an `X-Workspace-Key` header that the web client
generates and stores locally. This separates datasets between browsers; it is
not user authentication (see [SECURITY.md](docs/SECURITY.md)).

## Screenshots

Taken from the running application at 1440×1000, demonstration data.

**Landing**

![Landing page](docs/screenshots/01-landing.png)

**Agriculture — yield, rejection and field performance**

![Agriculture tab](docs/screenshots/03-agriculture.png)

**Exploratory analysis — distributions, relationships and time**

![Explore tab](docs/screenshots/05-explore.png)

**Statistics — a hypothesis test with assumptions and effect size**

![Statistics result](docs/screenshots/07-statistics-result.png)

**Modelling — held-out metrics, baseline comparison and feature importance**

![Model results](docs/screenshots/09-models.png)

**Data quality — a deliberately messy upload, scored and explained**

![Quality report for dirty data](docs/screenshots/12-dirty-quality.png)

## Architecture

```
backend/app/
  main.py                 FastAPI app, SPA hosting, health and meta
  core/                   settings and limits, SQLite session, ORM models, workspace isolation
  api/                    datasets, analytics, models and reports routers
  services/               ingestion, profiling, roles, quality, cleaning, frames, datasets,
                          eda, stats, agri, business, insights, ml, simulate, reports, utils
frontend/src/
  api.ts                  typed API client, workspace key, downloads
  components/             design system and Plotly chart wrappers
  pages/                  landing, dataset list, workspace with eleven sections
data/sample/original/     the preserved synthetic mango CSVs
tests/                    unit and integration tests
scripts/smoke.py          end-to-end HTTP workflow
docs/                     architecture, data dictionary, API, methodology, models,
                          testing, security, limitations
```

**Storage model.** Uploaded rows are immutable in `raw.parquet`; cleaning writes
`clean.parquet`; every operation is logged in SQLite. Analytical queries read the
working copy through DuckDB. Metadata — dataset names, profiles, roles, lineage
and run records — lives in `storage/myorchard.db`.

**Why the results are real.** Statistics call SciPy and statsmodels directly;
regression is statsmodels OLS; models are scikit-learn estimators with explicit
train/test splits; simulation is arithmetic on observed totals. The platform has
no language model and no generated numbers. Interpretations are templates filled
with computed values, and every result carries its method, assumptions and
limitations.

## Datasets

The demonstration dataset in `data/sample/original/` is the original synthetic
mango dataset: 15 seasons (2011-12 to 2025-26), 7 tables — seasons, varieties,
orchard blocks, buyers, harvest, sales and expenses — 1,075 rows and 42 columns.
**It is synthetic.** Every business, person and transaction is fictional.

Uploading replaces nothing: each upload becomes its own dataset in your
workspace, and the original CSVs are never modified.

## What is verified

| Check | Result |
| --- | --- |
| `pytest` suite | **84 passed** — statistics vs SciPy, cleaning, quality, profiling, EDA, simulation, discoveries, ML and HTTP integration |
| `scripts/smoke.py` | **77/77 checks** — full API workflow, isolation, uploads, ML, three report formats, deletion |
| Frontend type check | `tsc --noEmit` clean |
| Production build | `vite build` succeeds |
| Browser pass | All eleven sections loaded with zero console errors and zero failed requests |
| Browser interactions | Hypothesis test, OLS regression, random-forest training with cross-validation, scenario simulation, cleaning preview and a browser CSV upload exercised successfully |

Not verified: the report download button was not clicked in a browser (the three
report endpoints are covered by the smoke workflow); cleaning *apply/reset* was
exercised through the API and unit tests but not re-clicked in the UI after the
final rebuild; no load or concurrency benchmark was run. Details in
[docs/TESTING.md](docs/TESTING.md).

## Limitations

No cross-table join builder, no causal inference, rule-based (not generative)
discovery, no background job queue, workspace-key isolation rather than accounts,
and limits on rows, columns and upload size. The complete list — including
analytical gaps such as imputation methods, time-series models and currency
conversion — is in [docs/LIMITATIONS.md](docs/LIMITATIONS.md).

## Documentation

| Document | Contents |
| --- | --- |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | Components, data flow, storage layout, design decisions |
| [DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md) | The demonstration tables, columns and meanings |
| [API.md](docs/API.md) | Every endpoint, parameters and responses |
| [METHODOLOGY.md](docs/METHODOLOGY.md) | Statistical definitions, formulas and interpretation rules |
| [MODELS.md](docs/MODELS.md) | Validation protocols, metrics and guardrails |
| [TESTING.md](docs/TESTING.md) | What is tested, how to run it, what is not tested |
| [SECURITY.md](docs/SECURITY.md) | Isolation, upload handling, threat model, public-deployment checklist |
| [LIMITATIONS.md](docs/LIMITATIONS.md) | Honest boundaries and unimplemented capabilities |
| [DEPLOYMENT.md](docs/DEPLOYMENT.md) | Local, Docker and Render deployment, environment variables, free-plan limits |
| [USER_GUIDE.md](docs/USER_GUIDE.md) | Every workspace section, in order of use |
| [ROADMAP.md](docs/ROADMAP.md) | What is implemented, what is deferred and why |
| [WHY_MYORCHARD.md](docs/WHY_MYORCHARD.md) | Problem, proposition, principles and their implementation status |
| [PROBLEM_STATEMENT.md](docs/PROBLEM_STATEMENT.md) | The scattered-workflow problem and the structured alternative |
| [COMPETITIVE_POSITIONING.md](docs/COMPETITIVE_POSITIONING.md) | Honest comparison with search, AI, spreadsheets, BI, Python/R and statistical software |
| [USE_CASES.md](docs/USE_CASES.md) | Three complete workflows with method, interpretation and limitations |
| [ANALYTICAL_TRUST.md](docs/ANALYTICAL_TRUST.md) | Assumptions, validation, leakage control, reproducibility and evidence |
| [CHANGELOG.md](CHANGELOG.md) | What changed in the rebuild |
