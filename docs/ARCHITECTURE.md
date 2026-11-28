# Architecture

MYOrchard is a two-tier application: a React single-page client and a Python
analytics API. Both are served by the same process in the normal deployment
model, so there is no cross-origin configuration to get wrong.

```
browser ──────────────► FastAPI (uvicorn)
   │                      ├── /api/...  REST endpoints
   │                      └── /         React build (frontend/dist)
   │
   └── fetch + X-Workspace-Key
                          │
                          ▼
                 service layer (pure Python)
                 ├── ingestion → profiling → quality
                 ├── cleaning + lineage
                 ├── eda / stats / agri / business / insights
                 ├── ml (train, forecast, cluster, anomaly, predict)
                 ├── simulation
                 └── reports (PDF / XLSX / CSV)
                          │
             ┌────────────┴─────────────┐
             ▼                          ▼
   SQLite metadata DB          Parquet per dataset/table
   (datasets, profiles,        storage/datasets/<id>/<table>/
    lineage, runs, reports)     raw.parquet + clean.parquet
```

## Design principles

1. **The data never enters the metadata database.** Uploaded rows are stored as
   Parquet files, one pair per table and version. SQLite holds only catalogue
   data, column profiles, lineage, run history and report records. This keeps
   the database small and avoids loading large tables into memory for metadata
   operations.
2. **Raw is immutable.** `raw.parquet` is written once at ingestion.
   `clean.parquet` is the working copy; every cleaning operation rewrites it and
   appends a `CleaningStep` row. "Reset table" restores from raw without
   deleting the history.
3. **Semantics, not column names.** A role-inference layer maps each column to a
   meaning (`price`, `quantity`, `area`, `date`, `customer`, ...). Analytical
   modules locate fields by role and token matching, and users can override any
   inference. Nothing in the analysis code assumes "mango", "harvested_kg" or a
   fixed schema.
4. **Analytics are pure functions.** Services take a DataFrame and return plain
   dictionaries containing numbers, chart data and prose built from those
   numbers. They do not read the database, which makes them directly testable
   (see `tests/`).
5. **Refuse rather than fake.** When a module's required fields or sample size
   are missing, it returns `available: false` with a reason, or raises a typed
   error that the API maps to 422. It never substitutes an estimate.

## Backend layout

| Path | Responsibility |
| --- | --- |
| `backend/app/main.py` | FastAPI app, static SPA mount, health/meta |
| `backend/app/core/config.py` | Paths, resource limits, defaults (single source of truth) |
| `backend/app/core/models.py` | SQLAlchemy schema: datasets, tables, mappings, steps, runs, reports |
| `backend/app/core/db.py` | Engine, session scope, SQLite pragmas |
| `backend/app/core/security.py` | Workspace-key → owner id, ownership assertion |
| `backend/app/api/datasets.py` | Upload, CRUD, rows, mappings, cleaning, lineage, export |
| `backend/app/api/analytics.py` | EDA, statistics, domain modules, insights, simulation |
| `backend/app/api/models.py` | Training, listing, prediction, deletion |
| `backend/app/api/reports.py` | PDF/XLSX/CSV/JSON generation and history |
| `backend/app/services/ingestion.py` | File validation, CSV/Excel parsing, type inference, key discovery |
| `backend/app/services/profiling.py` | Column/table profiles and consistency checks |
| `backend/app/services/quality.py` | Weighted, documented quality score |
| `backend/app/services/cleaning.py` | Transformation operations and diff preview |
| `backend/app/services/frames.py` | Parquet I/O and DuckDB paginated queries |
| `backend/app/services/roles.py` | Semantic role inference |
| `backend/app/services/eda.py` | Univariate, bivariate, multivariate, temporal |
| `backend/app/services/stats.py` | Tests, effect sizes, assumptions, OLS |
| `backend/app/services/agri.py` | Production, yield, quality, block/variety analytics |
| `backend/app/services/business.py` | Revenue, margin, product, customer, trends |
| `backend/app/services/insights.py` | Rule-based discovery and ranking |
| `backend/app/services/ml.py` | Supervised, clustering, anomaly, forecasting, persistence |
| `backend/app/services/simulate.py` | Deterministic scenario arithmetic and sensitivity |
| `backend/app/services/reports.py` | Report assembly and rendering |

## Request lifecycle (upload)

1. `POST /api/datasets` validates extension and size, rejects binary payloads.
2. Each file is parsed (CSV with delimiter sniffing and encoding fallbacks;
   Excel sheet by sheet). Column names are normalised and de-duplicated.
3. Row/column limits are enforced before profiling.
4. Baselines are written to `raw.parquet`; inferred types (dates, numeric
   strings) produce `clean.parquet` and an automatic `infer_types` step that
   records exactly what was converted.
5. Every column is profiled; probable foreign keys are discovered by name
   pattern, uniqueness and value overlap — as suggestions, never applied.
6. Metadata and quality scores are stored; the response contains the full
   profile so the client can render immediately.

## Frontend layout

`frontend/src` contains `api.ts` (typed fetch client with the workspace key),
`components/` (design-system primitives and Plotly wrappers) and `pages/` with
one file per analysis section. The dataset workspace is a routed shell
(`pages/Workspace.tsx`) with eleven sections that each fetch only what they
render, so opening the app does not run every analysis.

## Storage and isolation

Each request carries `X-Workspace-Key`. The server hashes it and filters every
query by the digest. Dataset directories are named by generated UUIDs and table
names are slugified, so a crafted table name cannot escape the dataset folder.
Deleting a dataset removes its metadata row (cascade), Parquet directory,
reports and model artifacts.

## Performance choices

* DuckDB reads Parquet for pagination, search and counts, so only the requested
  page is materialised.
* CSV parsing caps rows at read time; Excel is loaded per sheet.
* Charts receive samples (≤2,000 points) rather than every record.
* Correlation and PCA cap the number of input columns.
* Models cap permutation-importance samples and one-hot cardinality.

## Trade-offs recorded honestly

* SQLite + Parquet rather than PostgreSQL + object storage: simpler to run for
  a single-node deployment, at the cost of concurrent-writer scalability.
* Workspace-key isolation rather than full authentication: appropriate for a
  locally hosted tool, not for public multi-tenant hosting (documented in
  `SECURITY.md`).
* Report charts are summary bar charts drawn with reportlab; full interactive
  charts live in the application rather than being flattened into PDF.
