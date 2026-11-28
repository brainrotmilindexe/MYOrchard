# Security, privacy and data handling

MYOrchard is designed to run locally or on a trusted single-node server. This
document states exactly what it does and does not protect.

## What is protected

### Workspace isolation

Every API request must carry `X-Workspace-Key`. The server hashes the key
(SHA-256) and stores only the digest as `owner_id`. Every dataset query —
read, write, delete, rows, analytics, models, reports — is filtered by that
digest. A request for another workspace's dataset returns `404`, not `403`, so
the existence of other datasets is not disclosed.

The web client generates a random key on first use and keeps it in
`localStorage`. Clearing browser storage creates a new, empty workspace; the old
data is not reachable without the old key.

**This is isolation, not authentication.** There is no password, no account, no
identity provider, no session expiry and no audit trail of who accessed what.
Anyone who obtains a workspace key can read that workspace's data. Do not expose
this application to the public internet as-is; see "Before public deployment".

### Upload handling

* Only `.csv`, `.xlsx`, `.xls` and `.xlsm` are accepted; the extension check is
  combined with content checks.
* Files are size-limited (100 MB default) and rejected if empty.
* Payloads containing NUL bytes in the first 64 KB are rejected as binary.
* Spreadsheet files are read as data only. **Macros are never executed** and
  formulas are not evaluated by the application.
* Filenames are reduced to their base name (`Path(filename).name`), removing any
  directory components, so a crafted name cannot traverse the filesystem.
* Table names are slugified to `[a-z0-9_]` before becoming directory names.
  Dataset directories use server-generated UUIDs. A path-traversal attempt
  therefore has nothing to attach to.
* Row and column limits are enforced before profiling to bound memory use.

### Storage

* Uploaded rows: `storage/datasets/<uuid>/<table>/raw.parquet` and
  `clean.parquet`.
* Metadata (names, profiles, lineage, run summaries): SQLite at
  `storage/myorchard.db`.
* Reports and model artifacts: `storage/reports/...`, `storage/models/...`.
* Nothing is sent to a third-party service. There are no analytics SDKs, no
  telemetry and no outbound network calls from the backend.

### Injection and execution

* All relational access goes through SQLAlchemy with bound parameters.
* DuckDB queries interpolate only server-generated Parquet paths plus validated
  column identifiers (checked against the actual schema); the free-text search
  term is passed as a bound parameter.
* Column names used in `ORDER BY` are validated against the table schema.
* User-supplied formulas are **not executed**. The simulation endpoint rejects
  `custom_formula` and exposes only fixed, auditable levers.
* No uploaded content is ever `eval`'d, imported, or interpreted as code.

### Secrets

The application requires no third-party API keys and ships no credentials. All
configuration is environment-variable based (`MYORCHARD_*`). Keep any `.env` file
out of version control; `.gitignore` already excludes `.env*`.

### Logging

The API logs request method/path at INFO and unexpected exceptions with
tracebacks at ERROR. It does not log dataset contents, workspace keys or row
values. Uploaded records never appear in logs.

## Data deletion and retention

* `DELETE /api/datasets/{id}` removes the metadata row (cascading to tables,
  mappings, lineage, runs and report records), the Parquet directory, stored
  reports and model artifacts for that dataset.
* There is no automatic retention policy: data persists until deleted. Nothing
  is backed up automatically — back up `storage/` if you need durability.
* Deleting the workspace key from the browser does not delete server data; use
  the delete action or remove `storage/`.

## Threat model summary

| Threat | Mitigation | Residual risk |
| --- | --- | --- |
| Reading another workspace's data | Hashed owner filter on every query | Key theft grants full access |
| Malicious upload | Extension + size + binary checks, data-only parsing, no macro execution | Parser-level vulnerabilities in pandas/openpyxl |
| Path traversal | Base-name extraction, slugified table names, UUID directories | — |
| SQL injection | Bound parameters; identifier validation | — |
| Code execution via formulas | Formulas rejected | — |
| Resource exhaustion | Row/column/size limits, DuckDB memory cap, page-size caps | No per-request rate limiting or CPU quotas |
| Model artifact tampering | Artifacts stored server-side, never uploaded or downloadable | `pickle` load would execute tampered code; protect filesystem access |

## Before public deployment

This build is not hardened for the open internet. To host it publicly you would
at minimum need:

1. Real authentication and authorisation (replace the workspace-key dependency
   with an identity provider), plus per-user rate limiting.
2. TLS termination and security headers (HSTS, CSP, `X-Content-Type-Options`).
3. A reverse proxy with request-size limits, timeouts and upload scanning.
4. Moving storage to a managed database and object store with encryption at rest,
   plus backups.
5. Isolating model artifacts from any path a tenant can write to.
6. A privacy policy covering retention, deletion and lawful basis, since the
   platform handles business data that may be commercially sensitive.

## Reporting a vulnerability

Open an issue describing the problem without including real data or credentials.
