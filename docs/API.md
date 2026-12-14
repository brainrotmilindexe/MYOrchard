# API reference

Base URL: `/api`. Interactive documentation is served at `/docs` when the app
runs (FastAPI/OpenAPI).

## Authentication and isolation

Every request must include:

```
X-Workspace-Key: <16-128 chars: A-Z a-z 0-9 - _>
```

The server hashes the key and uses the digest as the dataset owner. Requests
without a valid key receive `401`; requests for another workspace's dataset
receive `404` (existence is not disclosed). The web client generates and stores
a key automatically. See `SECURITY.md` for what this is and is not.

Errors use FastAPI's shape: `{"detail": "message"}` with status `400` (invalid
input), `401` (missing key), `404` (not found), `413` (too large),
`422` (analytically unsuitable request), `500` (unexpected).

## Health and metadata

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/api/health` | Status, version and configured limits |
| GET | `/api/meta` | Roles, cleaning operations, report kinds, constants |

## Datasets

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/api/datasets` | List summaries: tables, rows, columns, quality |
| POST | `/api/datasets` | `multipart/form-data`: `files[]`, `name`, `description` |
| POST | `/api/datasets/demo` | Install the preserved synthetic demo dataset (idempotent) |
| GET | `/api/datasets/{id}` | Full detail: profiles, quality, relationships, lineage |
| PATCH | `/api/datasets/{id}` | `{name?, description?}` |
| DELETE | `/api/datasets/{id}` | Removes metadata, Parquet, reports, models |

Upload constraints: `.csv`, `.xlsx`, `.xls`, `.xlsm`, `.json`, `.parquet`; ≤ 100 MB
per file; ≤ 10 files; ≤ 2,000,000 rows and 300 columns per table; binary/NUL
payloads rejected (valid Parquet files are exempt from the NUL check). JSON must
be an array of objects, a single object, or an object of equal-length columns.

## Tables and records

| Method | Path | Params |
| --- | --- | --- |
| GET | `/api/datasets/{id}/tables/{table}/rows` | `limit`(≤500), `offset`, `sort`, `order`, `search` |
| GET | `/api/datasets/{id}/tables/{table}/export` | `fmt=csv\|xlsx` |
| GET | `/api/datasets/{id}/tables/{table}/profile` | Current profile + quality |
| GET | `/api/datasets/{id}/tables/{table}/missingness` | Missingness summary |
| GET | `/api/datasets/{id}/quality` | Quality for every table plus methodology |
| GET | `/api/datasets/{id}/lineage` | Ordered cleaning steps |
| PUT | `/api/datasets/{id}/mappings` | `{mappings: [{table_name, column, role, unit?}]}` |
| POST | `/api/datasets/{id}/clean` | Operation with `preview: true\|false` |

Cleaning operations: `drop_duplicates`, `fill_missing`, `drop_missing`,
`convert_type`, `normalize_category`, `clip_outliers`, `rename_column`,
`strip_whitespace`, `parse_dates`, `reset_table`.

```json
POST /api/datasets/{id}/clean
{
  "table_name": "sales",
  "operation": "fill_missing",
  "params": {"column": "discount_amount", "strategy": "median"},
  "preview": false
}
```

Response: `applied`, `rows_affected`, `summary`, `preview_rows` (cell-level
before/after), refreshed `table` summary and `profile`.

## Exploratory analysis

| Method | Path | Params |
| --- | --- | --- |
| GET | `.../tables/{table}/eda/overview` | Automatic analysis selection |
| GET | `.../eda/univariate` | `column` |
| GET | `.../eda/bivariate` | `x`, `y` |
| GET | `.../eda/correlation` | `columns` (CSV), `method=pearson\|spearman` |
| GET | `.../eda/groups` | `measure`, `group` |
| GET | `.../eda/temporal` | `date_column`, `measure`, `freq=D\|W\|ME\|QE\|YE`, `agg=sum\|mean` |
| GET | `.../eda/pca` | `columns` (CSV, ≤ 20) |

## Statistics

```json
POST /api/datasets/{id}/stats/test
{
  "table_name": "harvest",
  "test": "auto",
  "measure": "harvested_kg",
  "group": "block_id",
  "group_b": null,
  "mu": 0,
  "alpha": 0.05
}
```

Tests: `auto`, `one_sample_ttest`, `two_sample_ttest`, `welch_ttest`,
`paired_ttest`, `mann_whitney`, `wilcoxon`, `anova`, `kruskal`, `chi_square`,
`correlation`.

```json
POST /api/datasets/{id}/stats/regression
{"table_name": "harvest", "target": "harvested_kg",
 "predictors": ["acres_allocated", "rejected_kg"], "include_intercept": true}
```

Both return `statistic`, `p_value`, effect size, assumption checks (with
verdicts), `interpretation` and `limitations`.

## Domain analytics

| Method | Path | Params |
| --- | --- | --- |
| GET | `/api/datasets/{id}/agriculture` | optional `table`; `422` if unsupported |
| GET | `/api/datasets/{id}/business` | optional `table`; `422` if unsupported |
| GET | `/api/datasets/{id}/insights` | Ranked discoveries across tables |
| POST | `/api/datasets/{id}/simulate` | See below |

```json
POST /api/datasets/{id}/simulate
{
  "table_name": "sales",
  "target_metric": "revenue",
  "assumptions": {"price_change_pct": 10, "volume_change_pct": -5,
                  "cost_change_pct": 0, "wastage_change_pct": 0},
  "baseline": {"buyer_id": "C001"}
}
```

`custom_formula` is deliberately rejected (no code execution). The response
includes baseline, scenario, deltas, the formula with numbers substituted,
one-at-a-time sensitivity and a tornado view.

## Machine learning

| Method | Path | Notes |
| --- | --- | --- |
| POST | `/api/datasets/{id}/models` | Train; body below |
| GET | `/api/datasets/{id}/models` | Run history |
| GET | `/api/datasets/{id}/models/{run_id}` | One run |
| POST | `/api/datasets/{id}/models/{run_id}/predict` | `{model_run_id, records[]}` |
| DELETE | `/api/datasets/{id}/models/{run_id}` | Remove run + artifact |

```json
POST /api/datasets/{id}/models
{
  "table_name": "harvest",
  "task": "regression",
  "target": "harvested_kg",
  "features": ["acres_allocated", "block_id", "variety_id"],
  "algorithm": "random_forest",
  "time_column": null,
  "test_fraction": 0.25,
  "horizon": 6,
  "n_clusters": 3
}
```

Tasks: `regression`, `classification`, `clustering`, `anomaly`, `forecast`.
Unsupported requests return `422` with the reason (too few rows, constant
target, single class, short series).

## Reports

| Method | Path | Params |
| --- | --- | --- |
| GET | `/api/datasets/{id}/reports` | Export history |
| GET | `/api/datasets/{id}/reports/{kind}` | `fmt=pdf\|xlsx\|csv\|json\|html`, optional `model_run_id` |

Kinds: `executive`, `data_quality`, `eda`, `agriculture`, `business`,
`insights`, `model`, `statistics`.

Reports are recomputed at export time and streamed with
`Content-Disposition: attachment`.
