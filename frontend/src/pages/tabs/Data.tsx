import { useMemo, useState } from "react";
import { api, downloads } from "../../api";
import { Badge, Callout, Card, DataTable, ErrorBox, Field, Loading, Select, StateBlock, useAsync } from "../../components/ui";
import type { TabProps } from "./types";
import { columnOptions, columnsOf, numericColumns, tableOptions } from "./types";

const OPERATIONS = [
  { value: "drop_duplicates", label: "Remove duplicate rows" },
  { value: "fill_missing", label: "Fill missing values" },
  { value: "drop_missing", label: "Remove rows with missing values" },
  { value: "convert_type", label: "Convert column type" },
  { value: "normalize_category", label: "Normalise category labels" },
  { value: "clip_outliers", label: "Clip outliers (winsorize)" },
  { value: "rename_column", label: "Rename a column" },
  { value: "strip_whitespace", label: "Strip whitespace" },
  { value: "parse_dates", label: "Parse dates" },
  { value: "reset_table", label: "Reset table to original upload" },
];

const ROLES = [
  "identifier", "date", "boolean", "measure", "money", "price", "quantity",
  "area", "yield", "cost", "margin", "grade", "crop", "customer", "segment",
  "category", "text", "number",
];

const NEEDS_COLUMN = new Set([
  "fill_missing", "drop_missing", "convert_type", "normalize_category",
  "clip_outliers", "rename_column", "parse_dates",
]);

function cellText(value: any): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "number") {
    return Number.isFinite(value)
      ? value.toLocaleString(undefined, { maximumFractionDigits: 6 })
      : String(value);
  }
  if (typeof value === "string" && /^\d{4}-\d{2}-\d{2}T00:00:00/.test(value)) {
    return value.slice(0, 10);
  }
  return String(value);
}

export default function DataTab({ dataset, table, setTable, reload }: TabProps) {
  const columns = columnsOf(dataset, table);
  const numeric = useMemo(() => numericColumns(dataset, table).map((c: any) => c.name), [dataset, table]);
  const [page, setPage] = useState(0);
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState("");
  const [order, setOrder] = useState("asc");
  const pageSize = 25;

  const rows = useAsync(
    () => api.rows(dataset.id, table, { limit: pageSize, offset: page * pageSize, sort, order, search }),
    [dataset.id, table, page, sort, order, search]
  );
  const [lineageVersion, setLineageVersion] = useState(0);
  const lineage = useAsync(() => api.lineage(dataset.id), [dataset.id, lineageVersion]);

  const [draftRoles, setDraftRoles] = useState<Record<string, { role: string; unit: string }>>({});
  const [mappingBusy, setMappingBusy] = useState(false);
  const [mappingMsg, setMappingMsg] = useState<string | null>(null);

  const [op, setOp] = useState("drop_duplicates");
  const [column, setColumn] = useState("");
  const [strategy, setStrategy] = useState("median");
  const [fillValue, setFillValue] = useState("");
  const [targetType, setTargetType] = useState("numeric");
  const [normalizeMode, setNormalizeMode] = useState("trim_lower");
  const [newName, setNewName] = useState("");
  const [lowerQ, setLowerQ] = useState(0.01);
  const [upperQ, setUpperQ] = useState(0.99);
  const [preview, setPreview] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [cleanError, setCleanError] = useState<string | null>(null);

  function buildParams() {
    const params: Record<string, any> = {};
    if (NEEDS_COLUMN.has(op)) {
      if (!column) throw new Error("Choose a column for this operation");
      params.column = column;
    }
    if (op === "fill_missing") {
      params.strategy = strategy;
      if (strategy === "constant") params.value = fillValue;
    }
    if (op === "convert_type") params.target = targetType;
    if (op === "normalize_category") params.mode = normalizeMode;
    if (op === "clip_outliers") {
      params.lower_quantile = lowerQ;
      params.upper_quantile = upperQ;
    }
    if (op === "rename_column") {
      if (!newName.trim()) throw new Error("Enter the new column name");
      params.new_name = newName.trim();
    }
    return params;
  }

  async function runClean(apply: boolean) {
    setBusy(true);
    setCleanError(null);
    try {
      const result = await api.clean(dataset.id, { table_name: table, operation: op, params: buildParams(), preview: apply ? false : true });
      setPreview(result);
      if (apply) {
        reload();
        setLineageVersion((v) => v + 1);
      }
    } catch (err: any) {
      setCleanError(err.message ?? "Cleaning failed");
    } finally {
      setBusy(false);
    }
  }

  async function saveMappings() {
    setMappingBusy(true);
    setMappingMsg(null);
    try {
      const mappings = columns.map((col: any) => ({
        table_name: table,
        column: col.name,
        role: draftRoles[col.name]?.role ?? col.role,
        unit: draftRoles[col.name]?.unit ?? col.unit ?? null,
      }));
      await api.mappings(dataset.id, mappings);
      setMappingMsg("Column meanings saved. Domain modules and analyses now use these roles.");
      setDraftRoles({});
      reload();
    } catch (err: any) {
      setMappingMsg(err.message ?? "Could not save mappings");
    } finally {
      setMappingBusy(false);
    }
  }

  const tableInfo = dataset.table_details.find((t: any) => t.name === table);

  return (
    <div className="stack">
      <Card>
        <div className="field-row">
          <Select label="Table" value={table} onChange={(v) => { setTable(v); setPage(0); setSort(""); setPreview(null); }} options={tableOptions(dataset)} />
          <div className="row" style={{ gap: 8, justifyContent: "flex-end" }}>
            <button className="btn btn-sm" onClick={() => downloads.table(dataset.id, table, "csv")}>Export CSV</button>
            <button className="btn btn-sm" onClick={() => downloads.table(dataset.id, table, "xlsx")}>Export Excel</button>
          </div>
        </div>
        <div className="row" style={{ marginTop: 12, gap: 8 }}>
          <Badge>{tableInfo?.n_rows?.toLocaleString()} rows</Badge>
          <Badge>{tableInfo?.n_columns} columns</Badge>
          {tableInfo?.original_filename && <Badge tone="neutral">source: {tableInfo.original_filename}</Badge>}
          {tableInfo?.relationships?.length > 0 && <Badge tone="accent">{tableInfo.relationships.length} detected key(s)</Badge>}
        </div>
      </Card>

      <Card
        title="Records"
        subtitle="The current cleaned version. Sort by clicking a header; search scans text columns."
        actions={
          <div className="row">
            <input
              type="search"
              placeholder="Search records…"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  setSearch(searchInput);
                  setPage(0);
                }
              }}
              style={{ width: 200 }}
            />
            <button className="btn btn-sm" onClick={() => { setSearch(searchInput); setPage(0); }}>Search</button>
            {search && (
              <button className="btn btn-sm btn-ghost" onClick={() => { setSearch(""); setSearchInput(""); }}>
                Clear
              </button>
            )}
          </div>
        }
      >
        <StateBlock loading={rows.loading} error={rows.error} label="Reading records…">
          {rows.data && (
            <>
              <div className="table-wrap" style={{ maxHeight: 420 }}>
                <table className="data">
                  <thead>
                    <tr>
                      {columns.map((col: any) => (
                        <th
                          key={col.name}
                          style={{ cursor: "pointer" }}
                          onClick={() => {
                            setSort(col.name);
                            setOrder(sort === col.name && order === "asc" ? "desc" : "asc");
                          }}
                        >
                          {col.name}
                          {sort === col.name ? (order === "asc" ? " ↑" : " ↓") : ""}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {rows.data.rows.map((row: any, idx: number) => (
                      <tr key={idx}>
                        {columns.map((col: any) => (
                          <td key={col.name} className={numeric.includes(col.name) ? "num" : ""}>
                            {cellText(row[col.name])}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="row-between" style={{ marginTop: 10 }}>
                <span className="small muted">
                  Showing {rows.data.offset + 1}–{Math.min(rows.data.offset + pageSize, rows.data.total)} of{" "}
                  {rows.data.total.toLocaleString()}
                </span>
                <div className="row">
                  <button className="btn btn-sm" disabled={page === 0} onClick={() => setPage((p) => Math.max(0, p - 1))}>← Previous</button>
                  <button className="btn btn-sm" disabled={(page + 1) * pageSize >= rows.data.total} onClick={() => setPage((p) => p + 1)}>Next →</button>
                </div>
              </div>
            </>
          )}
        </StateBlock>
      </Card>

      <Card
        title="Column meanings"
        subtitle="Inferred roles drive which analyses run. Correct anything ambiguous — the platform never guesses silently."
        actions={<button className="btn btn-primary btn-sm" onClick={saveMappings} disabled={mappingBusy}>{mappingBusy ? "Saving…" : "Save meanings"}</button>}
      >
        {mappingMsg && <Callout tone="neutral">{mappingMsg}</Callout>}
        <div className="table-wrap" style={{ maxHeight: 380 }}>
          <table className="data">
            <thead>
              <tr>
                <th>Column</th>
                <th>Type</th>
                <th>Inferred</th>
                <th>Confidence</th>
                <th>Use as</th>
                <th>Unit</th>
                <th>Why</th>
              </tr>
            </thead>
            <tbody>
              {columns.map((col: any) => {
                const full = (tableInfo.profile?.columns ?? []).find((c: any) => c.name === col.name) ?? {};
                const current = draftRoles[col.name] ?? { role: col.role, unit: col.unit ?? "" };
                return (
                  <tr key={col.name}>
                    <td><strong>{col.name}</strong></td>
                    <td className="mono">{col.dtype}</td>
                    <td><Badge tone="neutral">{full.inferred_role ?? col.role}</Badge></td>
                    <td className="small muted">{full.role_confidence ? `${Math.round(full.role_confidence * 100)}%` : "—"}</td>
                    <td>
                      <select
                        className="role-select"
                        value={current.role}
                        onChange={(e) => setDraftRoles((d) => ({ ...d, [col.name]: { ...current, role: e.target.value } }))}
                      >
                        {ROLES.map((role) => <option key={role} value={role}>{role}</option>)}
                      </select>
                    </td>
                    <td>
                      <input
                        type="text"
                        value={current.unit ?? ""}
                        placeholder="—"
                        style={{ width: 80 }}
                        onChange={(e) => setDraftRoles((d) => ({ ...d, [col.name]: { ...current, unit: e.target.value } }))}
                      />
                    </td>
                    <td className="small muted" style={{ maxWidth: 280 }}>{full.role_reason ?? "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>

      <Card title="Cleaning" subtitle="Preview before applying. Applied operations are recorded and reproducible; raw data is always preserved.">
        <div className="field-row">
          <Select label="Operation" value={op} onChange={(v) => { setOp(v); setPreview(null); setCleanError(null); }} options={OPERATIONS} />
          {NEEDS_COLUMN.has(op) && (
            <Select
              label="Column"
              value={column}
              onChange={setColumn}
              options={columnOptions(columns)}
              placeholder="Choose a column"
            />
          )}
          {op === "fill_missing" && (
            <>
              <Select
                label="Strategy"
                value={strategy}
                onChange={setStrategy}
                options={[
                  { value: "median", label: "Median (numeric)" },
                  { value: "mean", label: "Mean (numeric)" },
                  { value: "mode", label: "Most frequent" },
                  { value: "constant", label: "Constant value" },
                  { value: "ffill", label: "Forward fill" },
                  { value: "bfill", label: "Backward fill" },
                ]}
              />
              {strategy === "constant" && (
                <Field label="Fill value">
                  <input type="text" value={fillValue} onChange={(e) => setFillValue(e.target.value)} />
                </Field>
              )}
            </>
          )}
          {op === "convert_type" && (
            <Select
              label="New type"
              value={targetType}
              onChange={setTargetType}
              options={[
                { value: "numeric", label: "Numeric" },
                { value: "datetime", label: "Date/time" },
                { value: "string", label: "Text" },
                { value: "category", label: "Category" },
                { value: "boolean", label: "Boolean" },
              ]}
            />
          )}
          {op === "normalize_category" && (
            <Select
              label="Normalisation"
              value={normalizeMode}
              onChange={setNormalizeMode}
              options={[
                { value: "trim_lower", label: "Trim + lowercase" },
                { value: "title", label: "Title Case" },
                { value: "upper", label: "UPPERCASE" },
                { value: "snake", label: "snake_case" },
              ]}
            />
          )}
          {op === "clip_outliers" && (
            <>
              <Field label="Lower quantile">
                <input type="number" step="0.01" min="0" max="0.5" value={lowerQ} onChange={(e) => setLowerQ(Number(e.target.value))} />
              </Field>
              <Field label="Upper quantile">
                <input type="number" step="0.01" min="0.5" max="1" value={upperQ} onChange={(e) => setUpperQ(Number(e.target.value))} />
              </Field>
            </>
          )}
          {op === "rename_column" && (
            <Field label="New name">
              <input type="text" value={newName} onChange={(e) => setNewName(e.target.value)} />
            </Field>
          )}
        </div>

        <div className="row" style={{ marginTop: 14 }}>
          <button className="btn" onClick={() => runClean(false)} disabled={busy}>Preview</button>
          <button className="btn btn-primary" onClick={() => runClean(true)} disabled={busy}>
            {busy ? <span className="spinner" /> : null} Apply operation
          </button>
          <span className="small muted">Outliers are only clipped when you explicitly ask for it.</span>
        </div>

        {cleanError && <ErrorBox message={cleanError} />}
        {busy && <Loading label="Applying transformation…" />}

        {preview && (
          <div className="stack-sm" style={{ marginTop: 16 }}>
            <Callout tone={preview.applied ? "accent" : "neutral"}>
              <strong>{preview.applied ? "Applied" : "Preview"}:</strong> {preview.summary} — {preview.rows_affected} row(s) affected.
            </Callout>
            {preview.preview_rows?.length > 0 && (
              <DataTable
                columns={[
                  { key: "row_index", label: "Row", num: true },
                  { key: "changed", label: "Changed cells", render: (r) => Object.entries(r.changed).map(([k, v]: any) => `${k}: ${v.before ?? "∅"} → ${v.after ?? "∅"}`).join(" · ") },
                ]}
                rows={preview.preview_rows}
              />
            )}
            {preview.applied && preview.table?.quality && (
              <p className="small muted">
                New quality score for {preview.table.name}: <strong>{preview.table.quality.score?.toFixed(1)}</strong> ({preview.table.quality.grade}),{" "}
                {preview.table.rows?.toLocaleString()} rows.
              </p>
            )}
          </div>
        )}
      </Card>

      <Card title="Processing history">
        <StateBlock loading={lineage.loading} error={lineage.error}>
          {lineage.data?.steps?.length ? (
            <DataTable
              columns={[
                { key: "table", label: "Table" },
                { key: "sequence", label: "#", num: true },
                { key: "operation", label: "Operation" },
                { key: "rows_affected", label: "Affected", num: true },
                { key: "summary", label: "Summary" },
                { key: "created_at", label: "When", render: (r) => new Date(r.created_at).toLocaleString() },
              ]}
              rows={lineage.data.steps}
            />
          ) : (
            <p className="muted">No transformations recorded yet.</p>
          )}
        </StateBlock>
      </Card>
    </div>
  );
}
