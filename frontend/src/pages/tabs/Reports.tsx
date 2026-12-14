import { useState } from "react";
import { api, downloads } from "../../api";
import { Badge, Callout, Card, DataTable, ErrorBox, StateBlock, useAsync } from "../../components/ui";
import type { TabProps } from "./types";

const REPORTS = [
  { kind: "executive", title: "Executive report", body: "Headline findings, quality, commercial and agricultural performance, ranked insights, methodology and limitations.", formats: ["pdf", "html", "xlsx", "csv"] },
  { kind: "data_quality", title: "Data quality report", body: "Scores, every component and input, all flagged issues per table, and the processing lineage.", formats: ["pdf", "html", "xlsx", "csv"] },
  { kind: "eda", title: "Exploratory report", body: "Variable mix, strongest associations, missingness and group comparisons.", formats: ["pdf", "html", "xlsx", "csv"] },
  { kind: "agriculture", title: "Agricultural report", body: "Production, yield per acre and hectare, rejection rates, variety and block performance, seasonality.", formats: ["pdf", "html", "xlsx", "csv"] },
  { kind: "business", title: "Commercial report", body: "Revenue, margin, product mix, customer concentration and growth decomposition.", formats: ["pdf", "html", "xlsx", "csv"] },
  { kind: "insights", title: "Insights report", body: "All discoveries with method, supporting numbers, confidence and limitations.", formats: ["pdf", "html", "xlsx", "csv"] },
  { kind: "model", title: "Model evaluation report", body: "The most recent model's metrics, validation scheme, diagnostics and stated limitations.", formats: ["pdf", "html", "xlsx", "csv"] },
];

export default function Reports({ dataset }: TabProps) {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const reports = useAsync(() => api.reports(dataset.id), [dataset.id, version]);

  async function exportReport(kind: string, fmt: "pdf" | "xlsx" | "csv" | "html") {
    const key = `${kind}-${fmt}`;
    setBusy(key);
    setError(null);
    try {
      await downloads.report(dataset.id, kind, fmt);
      setVersion((v) => v + 1);
    } catch (err: any) {
      setError(err.message ?? "Export failed");
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="stack">
      <Callout tone="neutral" title="What goes into a report">
        Every figure is recomputed from the current cleaned data at export time — no cached or invented numbers. Reports
        include the calculation basis, methodology and limitations, and mark synthetic demonstration data as synthetic.
      </Callout>

      {dataset.source === "demo" && (
        <Callout tone="gold">
          This dataset is synthetic. Exported reports state that explicitly so no reader mistakes the findings for real
          agricultural observations.
        </Callout>
      )}

      {error && <ErrorBox message={error} />}

      <div className="grid-2">
        {REPORTS.map((report) => (
          <Card key={report.kind} title={report.title} subtitle={report.body}>
            <div className="row">
              {report.formats.map((fmt) => (
                <button
                  key={fmt}
                  className={`btn btn-sm${fmt === "pdf" ? " btn-primary" : ""}`}
                  disabled={busy !== null}
                  onClick={() => exportReport(report.kind, fmt as "pdf" | "xlsx" | "csv" | "html")}
                >
                  {busy === `${report.kind}-${fmt}` ? <span className="spinner" /> : null}
                  {fmt.toUpperCase()}
                </button>
              ))}
            </div>
          </Card>
        ))}
      </div>

      <Card title="Recent exports" subtitle="Artifacts stored for this dataset on this server">
        <StateBlock loading={reports.loading} error={reports.error}>
          {reports.data?.reports?.length ? (
            <DataTable
              columns={[
                { key: "filename", label: "File" },
                { key: "kind", label: "Report" },
                { key: "format", label: "Format", render: (r) => <Badge tone="neutral">{r.format.toUpperCase()}</Badge> },
                { key: "size_bytes", label: "Size", num: true, render: (r) => (r.size_bytes ? `${(r.size_bytes / 1024).toFixed(0)} KB` : "—") },
                { key: "created_at", label: "Generated", render: (r) => new Date(r.created_at).toLocaleString() },
              ]}
              rows={reports.data.reports}
            />
          ) : (
            <p className="muted">No exports yet. Generate one above.</p>
          )}
        </StateBlock>
      </Card>
    </div>
  );
}
