# Roadmap

## Implemented

| Area | Status | Where |
| --- | --- | --- |
| CSV, Excel, JSON and Parquet ingestion | Done | `backend/app/services/ingestion.py` |
| Type inference, semantic roles, key discovery | Done | `services/profiling.py`, `roles.py`, `ingestion.py` |
| Data-quality scoring with components and issues | Done | `services/quality.py` |
| Cleaning with preview, lineage and reset | Done | `services/cleaning.py`, `api/datasets.py` |
| EDA: distributions, correlations, groups, temporal, PCA | Done | `services/eda.py` |
| Inferential statistics with assumptions and effect sizes | Done | `services/stats.py` |
| OLS regression with diagnostics | Done | `services/stats.py` |
| Agricultural analytics (production, yield, rejection, price) | Done | `services/agri.py` |
| Commercial analytics (revenue, margin, concentration) | Done | `services/business.py` |
| Rule-based insight engine | Done | `services/insights.py` |
| Regression, classification, clustering, anomaly, forecast | Done | `services/ml.py`, `api/models.py` |
| Scenario simulation with sensitivity | Done | `services/simulate.py` |
| PDF, HTML, Excel, CSV and JSON reports | Done | `services/reports.py`, `api/reports.py` |
| Markdown documentation set | Done | `README.md`, `docs/` |
| Backend test suite (99 tests) | Done | `tests/` |
| Docker image and Render deployment | Done | `Dockerfile`, `docs/DEPLOYMENT.md` |

## Deferred, with reasons

| Capability | Why it is not present |
| --- | --- |
| Monte Carlo simulation | Deterministic scenario arithmetic is implemented; probabilistic simulation is not. Would need distribution inputs, a seed policy and UI. |
| Linear-programming optimisation | No generic constraint model exists in the data. Building one would require a schema for resources and limits; not attempted rather than faked. |
| User accounts and authorisation | Workspaces are separated by a client-generated key, not authentication. Public demo only; see `SECURITY.md`. |
| Background job queue | Analyses run inline. The 2M-row and 100 MB caps keep request times bounded; long jobs are not queued. |
| Frontend unit and browser tests | Verified manually in a browser; automated frontend tests are not present. Backend and API tests are. |
| XGBoost, SVM, KNN, Naive Bayes | Scikit-learn tree ensembles, linear models, clustering and isolation forest cover the documented tasks. Extra algorithms were not added for list length. |
| Database migration to Postgres | SQLite suits a single instance. A multi-instance deployment would need a migration. |
| Nested JSON flattening | Explicitly refused rather than silently flattened. |
| Multiple-comparison correction and bootstrap intervals | Not implemented; effect sizes and confidence intervals are. |

## Next steps, in order

1. Frontend test harness (Vitest + Testing Library) for upload, filtering and
   report download flows.
2. Background worker for training and large reports, with job status polling.
3. Monte Carlo layer on top of the existing scenario arithmetic.
4. Optional accounts with per-user dataset ownership.
5. Postgres storage adapter for multi-instance deployment.
