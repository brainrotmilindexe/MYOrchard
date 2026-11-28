import { Link } from "react-router-dom";
import { api } from "../../api";
import { Badge, Callout, Card, DataTable, InsightBlock, KpiGrid, Loading, QualityBadge, StateBlock, fmt, pct, useAsync } from "../../components/ui";
import type { TabProps } from "./types";

export default function Overview({ dataset }: TabProps) {
  const insights = useAsync(() => api.insights(dataset.id), [dataset.id]);
  const rows = dataset.table_details ?? [];
  const totalRows = rows.reduce((sum: number, t: any) => sum + t.n_rows, 0);
  const totalCols = rows.reduce((sum: number, t: any) => sum + t.n_columns, 0);
  const roleCounts = rows.reduce((acc: Record<string, number>, t: any) => {
    for (const col of t.columns ?? []) acc[col.role] = (acc[col.role] ?? 0) + 1;
    return acc;
  }, {});
  const topRoles = Object.entries(roleCounts).sort((a, b) => (b[1] as number) - (a[1] as number)).slice(0, 8);
  const rolesWithQuality = rows.flatMap((t: any) => t.relationships ?? []);

  return (
    <div className="stack">
      <KpiGrid
        items={[
          { key: "tables", label: "Tables", value: rows.length, basis: rows.map((t: any) => t.name).join(", ") },
          { key: "rows", label: "Records", value: totalRows, basis: "sum of rows across tables" },
          { key: "cols", label: "Variables", value: totalCols, basis: "sum of columns across tables" },
          {
            key: "quality",
            label: "Mean quality",
            value: dataset.quality_score,
            format: "number",
            basis: "unweighted mean of per-table scores",
          },
        ]}
      />

      {dataset.description && <Callout tone="neutral">{dataset.description}</Callout>}
      {dataset.source === "demo" && (
        <Callout tone="gold" title="Synthetic data">
          This is the original MYOrchard mango dataset: 15 synthetic seasons (2011-12 to 2025-26) with harvest,
          sales, buyers, expenses, blocks and varieties. Every business, person and transaction is fictional.
          Findings illustrate the analytics engine — they are not real agricultural observations.
        </Callout>
      )}

      <Card
        title="Tables"
        subtitle="Click through to inspect records, columns and cleaning history"
        actions={<Link className="btn btn-sm" to={`/datasets/${dataset.id}/quality`}>Quality detail</Link>}
      >
        <DataTable
          columns={[
            { key: "name", label: "Table" },
            { key: "n_rows", label: "Rows", num: true },
            { key: "n_columns", label: "Columns", num: true },
            {
              key: "missing",
              label: "Missing cells",
              num: true,
              render: (row) => pct((row.profile?.columns ?? []).reduce((s: number, c: any) => s + (c.missing ?? 0), 0) / Math.max(1, row.n_rows * row.n_columns)),
            },
            { key: "dups", label: "Duplicate rows", num: true, render: (row) => fmt(row.profile?.duplicate_rows, 0) },
            {
              key: "roles",
              label: "Key semantics",
              render: (row) => (
                <div className="pill-list">
                  {(row.columns ?? [])
                    .filter((c: any) => ["money", "price", "quantity", "area", "yield", "cost", "crop", "customer", "date"].includes(c.role))
                    .slice(0, 3)
                    .map((c: any) => (
                      <Badge key={c.name} tone="neutral">
                        {c.name}: {c.role}
                      </Badge>
                    ))}
                  {(row.columns ?? []).filter((c: any) => ["money", "price", "quantity", "area", "yield", "cost", "crop", "customer", "date"].includes(c.role)).length > 3 && (
                    <Badge tone="neutral">+{(row.columns ?? []).filter((c: any) => ["money", "price", "quantity", "area", "yield", "cost", "crop", "customer", "date"].includes(c.role)).length - 3}</Badge>
                  )}
                </div>
              ),
            },
            {
              key: "quality",
              label: "Quality",
              render: (row) => <QualityBadge score={row.quality?.score} />,
            },
          ]}
          rows={rows}
        />
      </Card>

      <div className="grid-2">
        <Card title="Variable mix" subtitle="Semantic roles inferred across the dataset">
          <div className="stack-sm">
            {topRoles.map(([role, count]) => (
              <div key={role} className="comp-row">
                <span className="name">{role}</span>
                <div className="meter">
                  <div style={{ width: `${(Number(count) / Math.max(1, totalCols)) * 100}%` }} />
                </div>
                <span className="right small muted">{Number(count)}</span>
              </div>
            ))}
          </div>
          <p className="small muted" style={{ marginTop: 12, marginBottom: 0 }}>
            Roles drive which analyses appear. You can correct any inference in{" "}
            <Link to={`/datasets/${dataset.id}/data`}>Data &amp; cleaning → column meanings</Link>.
          </p>
        </Card>

        <Card title="Detected relationships" subtitle="Suggested keys between tables — confirm before relying on a join">
          {rolesWithQuality.length === 0 ? (
            <p className="muted small">No cross-table relationships were detected.</p>
          ) : (
            <DataTable
              columns={[
                { key: "child", label: "Child column", render: (r) => `${r.child_table}.${r.child_column}` },
                { key: "parent", label: "References", render: (r) => `${r.parent_table}.${r.parent_column}` },
                { key: "overlap", label: "Matched", num: true, render: (r) => pct(r.overlap_pct / 100, 0) },
                { key: "confidence", label: "Confidence", num: true },
              ]}
              rows={rolesWithQuality.slice(0, 8)}
            />
          )}
        </Card>
      </div>

      <Card
        title="Where to start"
        subtitle="The platform is arranged as a workflow; each step reuses the previous one's results"
        actions={<Link className="btn btn-sm btn-accent" to={`/datasets/${dataset.id}/insights`}>Open discoveries</Link>}
      >
        <DataTable
          columns={[
            { key: "step", label: "Step" },
            { key: "what", label: "What happens" },
            { key: "link", label: "", render: (row) => <Link to={`/datasets/${dataset.id}/${row.key}`}>{row.action} →</Link> },
          ]}
          rows={[
            { step: "1. Data", what: "Check records, confirm what each column means, apply documented cleaning.", key: "data", action: "Inspect" },
            { step: "2. Quality", what: "Read the score, its components and every flagged issue.", key: "quality", action: "Review" },
            { step: "3. Explore", what: "Distributions, correlations, group comparisons and time trends.", key: "explore", action: "Explore" },
            { step: "4. Statistics", what: "Test hypotheses with assumption checks and effect sizes.", key: "statistics", action: "Test" },
            { step: "5. Domains", what: "Agriculture and commercial intelligence, where the fields support it.", key: "agriculture", action: "Analyse" },
            { step: "6. Models", what: "Predict, forecast, cluster or detect anomalies with honest validation.", key: "models", action: "Model" },
            { step: "7. Simulate", what: "Test price, volume, cost and wastage assumptions.", key: "simulate", action: "Simulate" },
            { step: "8. Reports", what: "Export the results with methods and limitations.", key: "reports", action: "Export" },
          ]}
        />
      </Card>

      <Card title="Top discoveries" subtitle="Ranked by magnitude, data sufficiency and relevance">
        <StateBlock loading={insights.loading} error={insights.error} label="Scoring candidate insights…">
          {insights.data ? (
            <div className="stack">
              {insights.data.insights.slice(0, 3).map((insight: any, i: number) => (
                <InsightBlock key={insight.id} insight={insight} rank={i + 1} />
              ))}
              {insights.data.insights.length === 0 && <p className="muted">No material insights were found in this dataset.</p>}
            </div>
          ) : null}
        </StateBlock>
      </Card>

      {insights.loading && <Loading label="Generating discoveries…" />}
    </div>
  );
}
