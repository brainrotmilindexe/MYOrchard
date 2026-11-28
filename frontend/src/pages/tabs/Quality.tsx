import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api";
import { Callout, Card, DataTable, ErrorBox, Loading, StateBlock, fmt, pct, useAsync } from "../../components/ui";
import type { TabProps } from "./types";

const COMPONENT_COPY: Record<string, string> = {
  completeness: "Share of cells that are populated, averaged across columns.",
  validity: "Share of role-specific validity checks with no failure (dates parsing, non-negative quantities).",
  uniqueness: "Share of records that are not exact duplicate rows.",
  consistency: "Share of columns without case/whitespace variants or mixed types.",
  coverage: "Share of columns that contain at least one value, and non-emptiness of the table.",
  integrity: "Share of detected cross-table relationships without unmatchable keys.",
};

export default function Quality({ dataset }: TabProps) {
  const quality = useAsync(() => api.quality(dataset.id), [dataset.id]);
  const lineage = useAsync(() => api.lineage(dataset.id), [dataset.id]);
  const [selected, setSelected] = useState("");

  const tables = quality.data?.tables ?? [];
  const active = tables.find((t: any) => t.table === (selected || tables[0]?.table));

  return (
    <div className="stack">
      <Callout tone="neutral" title="How the score works">
        100 × (0.30 completeness + 0.20 validity + 0.15 uniqueness + 0.15 consistency + 0.10 coverage +
        0.10 integrity). Every component is reported with its raw inputs, so the score can be recomputed by hand.
        Outliers are flagged for investigation and are <em>not</em> counted as errors.
      </Callout>

      <StateBlock loading={quality.loading} error={quality.error} label="Reading quality metrics…">
        {tables.length > 0 && (
          <>
            <Card>
              <DataTable
                columns={[
                  { key: "table", label: "Table" },
                  { key: "rows", label: "Rows", num: true },
                  {
                    key: "score",
                    label: "Score",
                    num: true,
                    render: (r) => (
                      <strong style={{ color: r.quality.score >= 85 ? "var(--accent)" : r.quality.score >= 70 ? "var(--warn)" : "var(--danger)" }}>
                        {r.quality.score?.toFixed(1)}
                      </strong>
                    ),
                  },
                  { key: "grade", label: "Grade", num: true, render: (r) => `${r.quality.grade} · ${r.quality.label}` },
                  { key: "high", label: "High issues", num: true, render: (r) => fmt(r.quality.issue_counts?.high, 0) },
                  { key: "medium", label: "Medium", num: true, render: (r) => fmt(r.quality.issue_counts?.medium, 0) },
                  { key: "low", label: "Low", num: true, render: (r) => fmt(r.quality.issue_counts?.low, 0) },
                  {
                    key: "open",
                    label: "",
                    render: (r) => (
                      <button className="btn btn-sm" onClick={() => setSelected(r.table)}>
                        Details
                      </button>
                    ),
                  },
                ]}
                rows={tables}
              />
            </Card>

            {active && (
              <div className="grid-2">
                <Card title={`Score breakdown · ${active.table}`}>
                  <div className="score-ring">
                    <div>
                      <div className="score-number">{active.quality.score?.toFixed(0)}</div>
                      <div className="small muted">
                        /100 · grade {active.quality.grade} ({active.quality.label})
                      </div>
                    </div>
                  </div>
                  <div className="stack-sm" style={{ marginTop: 18 }}>
                    {Object.entries(active.quality.components ?? {}).map(([key, value]: [string, any]) => (
                      <div key={key}>
                        <div className="comp-row">
                          <span className="name">{key}</span>
                          <div className={`meter${value < 0.7 ? " bad" : value < 0.9 ? " warn" : ""}`}>
                            <div style={{ width: `${Math.max(2, value * 100)}%` }} />
                          </div>
                          <span className="right small muted">{pct(value, 0)}</span>
                        </div>
                        <div className="small muted" style={{ paddingLeft: 130, marginTop: 2 }}>
                          {COMPONENT_COPY[key]}
                        </div>
                      </div>
                    ))}
                  </div>
                  <div className="raw-json" style={{ marginTop: 16 }}>
                    weights = {JSON.stringify(active.quality.weights)}
                    <br />
                    inputs = {JSON.stringify(active.quality.inputs)}
                  </div>
                </Card>

                <Card title="Flagged issues" subtitle={`${active.quality.issues?.length ?? 0} issue(s), highest severity first`}>
                  {active.quality.issues?.length ? (
                    <DataTable
                      maxHeight={420}
                      columns={[
                        {
                          key: "severity",
                          label: "Severity",
                          render: (r) => (
                            <span className={`badge ${r.severity === "high" ? "danger" : r.severity === "medium" ? "gold" : "neutral"}`}>
                              {r.severity}
                            </span>
                          ),
                        },
                        { key: "category", label: "Category" },
                        { key: "column", label: "Column", render: (r) => r.column ?? "—" },
                        { key: "message", label: "Issue" },
                      ]}
                      rows={active.quality.issues}
                    />
                  ) : (
                    <p className="muted">No issues were flagged for this table.</p>
                  )}
                  <p className="small muted" style={{ marginTop: 10 }}>
                    Fix issues in <Link to={`/datasets/${dataset.id}/data`}>Data &amp; cleaning</Link>; each change is
                    logged to the lineage below.
                  </p>
                </Card>
              </div>
            )}
          </>
        )}
      </StateBlock>

      <Card title="Processing history" subtitle="Every transformation applied to this dataset, in order">
        <StateBlock loading={lineage.loading} error={lineage.error}>
          {lineage.data?.steps?.length ? (
            <DataTable
              columns={[
                { key: "table", label: "Table" },
                { key: "sequence", label: "#", num: true },
                { key: "operation", label: "Operation" },
                { key: "rows_affected", label: "Rows affected", num: true },
                { key: "summary", label: "What happened" },
                { key: "created_at", label: "When", render: (r) => new Date(r.created_at).toLocaleString() },
              ]}
              rows={lineage.data.steps}
            />
          ) : (
            <p className="muted">No transformations have been applied yet. Inferred types are the only automatic step.</p>
          )}
        </StateBlock>
      </Card>

      {quality.loading && <Loading />}
      {quality.error && <ErrorBox message={quality.error} />}
    </div>
  );
}
