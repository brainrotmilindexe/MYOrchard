import { useState } from "react";
import { api } from "../../api";
import { BarChart, LineChart } from "../../components/Chart";
import { Badge, Callout, Card, Caveats, DataTable, Empty, ErrorBox, KpiGrid, StateBlock, fmt, pct, useAsync } from "../../components/ui";
import type { TabProps } from "./types";
import { Select, tableOptions } from "./types-helpers";

export default function Agriculture({ dataset }: TabProps) {
  const [table, setTable] = useState("");
  const result = useAsync<any>(
    () => api.agriculture(dataset.id, table || undefined).catch((err): any => ({ __error: err.message })),
    [dataset.id, table]
  );

  const data = result.data;
  const error = data?.__error ?? result.error;

  return (
    <div className="stack">
      <Card subtitle="This module activates only when the data contains a production quantity plus agricultural context (area, crop/variety, block or season).">
        <div className="field-row">
          <Select
            label="Table"
            value={table}
            onChange={setTable}
            options={[{ value: "", label: "Auto-select best table" }, ...tableOptions(dataset)]}
          />
        </div>
        {data?.detected && (
          <div className="pill-list" style={{ marginTop: 12 }}>
            {Object.entries(data.detected)
              .filter(([, v]) => v)
              .slice(0, 10)
              .map(([k, v]) => (
                <Badge key={k} tone="neutral">
                  {k}: {String(v)}
                </Badge>
              ))}
          </div>
        )}
      </Card>

      <StateBlock loading={result.loading} error={error ?? null} label="Computing agricultural metrics…">
        {data && !data.available && (
          <Empty title="Agricultural analytics is not available for this dataset">
            <p className="muted">{data.reason}</p>
            {data.hint && <p className="small muted">{data.hint}</p>}
          </Empty>
        )}

        {data?.available && (
          <>
            <Card title={`Production analysis · ${data.table}`}>
              <KpiGrid items={data.kpis} />
            </Card>

            {data.findings?.length > 0 && (
              <Card title="What the numbers say">
                <ul style={{ margin: 0, paddingLeft: 18 }}>
                  {data.findings.map((f: string, i: number) => (
                    <li key={i} style={{ marginBottom: 6 }}>{f}</li>
                  ))}
                </ul>
              </Card>
            )}

            <div className="grid-2">
              <Card title="Production by variety" subtitle="Share of total output (kg)">
                {data.charts.production_by_variety?.length ? (
                  <>
                    <BarChart labels={data.charts.production_by_variety.map((v: any) => v.variety)} values={data.charts.production_by_variety.map((v: any) => v.production_kg)} yTitle="kg" />
                    <DataTable
                      columns={[
                        { key: "variety", label: "Variety" },
                        { key: "production_kg", label: "Production (kg)", num: true },
                        { key: "share", label: "Share", num: true, render: (r) => pct(r.share) },
                        { key: "yield_per_acre", label: "Yield/acre", num: true },
                        { key: "rejection_rate", label: "Rejection", num: true, render: (r) => (r.rejection_rate === null ? "—" : pct(r.rejection_rate)) },
                      ]}
                      rows={data.varieties}
                    />
                  </>
                ) : (
                  <p className="muted">No variety field detected.</p>
                )}
              </Card>

              <Card title="Yield by block" subtitle="Output per acre, with deviation from the block average">
                {data.charts.yield_by_block?.length ? (
                  <>
                    <BarChart labels={data.charts.yield_by_block.map((b: any) => b.block)} values={data.charts.yield_by_block.map((b: any) => b.yield_per_acre ?? 0)} yTitle="kg per acre" color="#b8862f" />
                    <DataTable
                      columns={[
                        { key: "block", label: "Block" },
                        { key: "production_kg", label: "Production", num: true },
                        { key: "area", label: "Area", num: true },
                        { key: "yield_per_acre", label: "Yield/acre", num: true },
                        { key: "vs_mean_pct", label: "vs mean", num: true, render: (r) => (r.vs_mean_pct === null || r.vs_mean_pct === undefined ? "—" : pct(r.vs_mean_pct)) },
                        { key: "rejection_rate", label: "Rejection", num: true, render: (r) => (r.rejection_rate === null ? "—" : pct(r.rejection_rate)) },
                      ]}
                      rows={data.blocks}
                    />
                  </>
                ) : (
                  <p className="muted">No block or field column detected.</p>
                )}
              </Card>
            </div>

            {data.seasons?.length > 0 && (
              <Card title="Seasonal performance" subtitle="Production and yield across periods">
                <LineChart
                  x={data.seasons.map((s: any) => s.season)}
                  series={[
                    { name: "Production (kg)", values: data.seasons.map((s: any) => s.production_kg) },
                    ...(data.seasons.some((s: any) => s.yield_per_acre)
                      ? [{ name: "Yield per acre", values: data.seasons.map((s: any) => s.yield_per_acre), color: "#b8862f" }]
                      : []),
                  ]}
                  xTitle="Season"
                />
                <DataTable
                  columns={[
                    { key: "season", label: "Season" },
                    { key: "production_kg", label: "Production (kg)", num: true },
                    { key: "area", label: "Area", num: true },
                    { key: "yield_per_acre", label: "Yield/acre", num: true },
                    { key: "rejection_rate", label: "Rejection", num: true, render: (r) => (r.rejection_rate === null ? "—" : pct(r.rejection_rate)) },
                  ]}
                  rows={data.seasons}
                  maxHeight={320}
                />
              </Card>
            )}

            <Card title="Financial linkage" subtitle="Only computed where price, revenue and cost fields exist">
              <DataTable
                columns={[
                  { key: "metric", label: "Metric" },
                  { key: "value", label: "Value", num: true },
                  { key: "basis", label: "Basis" },
                ]}
                rows={[
                  { metric: "Weighted average price", value: fmt(data.financial.weighted_price), basis: "revenue-weighted, if a price field exists" },
                  { metric: "Revenue", value: fmt(data.financial.revenue), basis: "sum of revenue field" },
                  { metric: "Cost", value: fmt(data.financial.cost), basis: "sum of cost field" },
                  { metric: "Gross margin", value: fmt(data.financial.gross_margin), basis: "revenue − cost" },
                  { metric: "Margin %", value: data.financial.margin_pct === null ? "—" : pct(data.financial.margin_pct), basis: "(revenue − cost) / revenue" },
                  { metric: "Revenue per kg", value: fmt(data.financial.revenue_per_kg), basis: "revenue / saleable output" },
                  { metric: "Revenue per acre", value: fmt(data.financial.revenue_per_acre), basis: "revenue / area" },
                ]}
              />
            </Card>

            {data.missing_capabilities?.length > 0 && (
              <Callout tone="gold" title="Capabilities omitted rather than estimated">
                {data.missing_capabilities.join("; ")}. Add or map these fields to enable the related metrics.
              </Callout>
            )}
            <Callout tone="neutral">{data.summary}</Callout>
            <Caveats items={data.notes} />
          </>
        )}
      </StateBlock>

      {error && !data && <ErrorBox message={String(error)} />}
    </div>
  );
}
