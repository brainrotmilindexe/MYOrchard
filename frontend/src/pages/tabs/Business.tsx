import { useState } from "react";
import { api } from "../../api";
import { BarChart, LineChart } from "../../components/Chart";
import { Badge, Callout, Card, Caveats, DataTable, Empty, ErrorBox, KpiGrid, StateBlock, fmt, pct, useAsync } from "../../components/ui";
import type { TabProps } from "./types";
import { Select, tableOptions } from "./types-helpers";

export default function Business({ dataset }: TabProps) {
  const [table, setTable] = useState("");
  const result = useAsync<any>(
    () => api.business(dataset.id, table || undefined).catch((err): any => ({ __error: err.message })),
    [dataset.id, table]
  );
  const data = result.data;
  const error = data?.__error ?? result.error;

  return (
    <div className="stack">
      <Card subtitle="Activates when the table contains revenue, or a unit price and quantity from which revenue can be derived. Every figure states its calculation basis.">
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
        {data?.derived_measures?.length > 0 && (
          <p className="small muted" style={{ marginTop: 8, marginBottom: 0 }}>
            Derived: {data.derived_measures.join("; ")}.
          </p>
        )}
      </Card>

      <StateBlock loading={result.loading} error={error ?? null} label="Computing commercial metrics…">
        {data && !data.available && (
          <Empty title="Commercial analytics is not available for this dataset">
            <p className="muted">{data.reason}</p>
            {data.hint && <p className="small muted">{data.hint}</p>}
          </Empty>
        )}

        {data?.available && (
          <>
            <Card title={`Commercial performance · ${data.table}`}>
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

            {data.trend?.length > 0 && (
              <Card title="Revenue over time" subtitle="Monthly totals from the date and revenue fields">
                <LineChart
                  x={data.trend.map((t: any) => t.month.slice(0, 7))}
                  series={[
                    { name: "Revenue", values: data.trend.map((t: any) => t.revenue) },
                    ...(data.trend.some((t: any) => t.quantity)
                      ? [{ name: "Quantity", values: data.trend.map((t: any) => t.quantity), color: "#b8862f" }]
                      : []),
                  ]}
                  xTitle="Month"
                />
                {data.growth?.revenue_change !== undefined && (
                  <div className="row">
                    <Badge tone={data.growth.revenue_change >= 0 ? "accent" : "danger"}>
                      revenue {pct(data.growth.revenue_change)} first → last period
                    </Badge>
                    {data.growth.volume_change !== null && data.growth.volume_change !== undefined && (
                      <Badge tone="neutral">volume {pct(data.growth.volume_change)}</Badge>
                    )}
                    {data.growth.implied_price_change !== null && data.growth.implied_price_change !== undefined && (
                      <Badge tone="gold">implied price {pct(data.growth.implied_price_change)}</Badge>
                    )}
                  </div>
                )}
              </Card>
            )}

            <div className="grid-2">
              <Card title="Product performance" subtitle="Revenue, price and margin by product">
                {data.products?.length ? (
                  <>
                    <BarChart labels={data.products.slice(0, 12).map((p: any) => p.product)} values={data.products.slice(0, 12).map((p: any) => p.revenue)} yTitle="Revenue" />
                    <DataTable
                      columns={[
                        { key: "product", label: "Product" },
                        { key: "revenue", label: "Revenue", num: true },
                        { key: "share", label: "Share", num: true, render: (r) => pct(r.share) },
                        { key: "quantity", label: "Units", num: true },
                        { key: "avg_price", label: "Avg price", num: true },
                        { key: "margin_pct", label: "Margin", num: true, render: (r) => (r.margin_pct === null ? "—" : pct(r.margin_pct)) },
                      ]}
                      rows={data.products}
                    />
                  </>
                ) : (
                  <p className="muted">No product or crop column detected.</p>
                )}
              </Card>

              <Card title="Customer concentration" subtitle="Revenue dependence on the largest buyers">
                {data.concentration?.top1_share !== undefined ? (
                  <div className="stack-sm">
                    <div className="kpi-grid">
                      <div className="kpi"><div className="kpi-label">Top customer</div><div className="kpi-value">{pct(data.concentration.top1_share)}</div><div className="kpi-unit">of revenue</div></div>
                      <div className="kpi"><div className="kpi-label">Top five</div><div className="kpi-value">{pct(data.concentration.top5_share)}</div><div className="kpi-unit">of revenue</div></div>
                      <div className="kpi"><div className="kpi-label">HHI</div><div className="kpi-value">{fmt(data.concentration.hhi, 3)}</div><div className="kpi-unit">concentration index</div></div>
                      <div className="kpi"><div className="kpi-label">Effective customers</div><div className="kpi-value">{fmt(data.concentration.effective_count, 1)}</div><div className="kpi-unit">equivalent equal-sized</div></div>
                    </div>
                    <Callout tone={data.concentration.top1_share > 0.25 ? "gold" : undefined}>
                      {data.concentration.interpretation}
                    </Callout>
                    {data.customer_summary && (
                      <p className="small muted">
                        {data.customer_summary.customers} customers · {data.customer_summary.orders} orders ·{" "}
                        {data.customer_summary.repeat_customer_share !== undefined
                          ? `${pct(data.customer_summary.repeat_customer_share)} repeat`
                          : ""}{" "}
                        · average revenue per customer {fmt(data.customer_summary.revenue_per_customer)}
                      </p>
                    )}
                  </div>
                ) : (
                  <p className="muted">No customer identifier detected.</p>
                )}
              </Card>
            </div>

            {data.customers?.length > 0 && (
              <Card title="Customer detail" subtitle="Observed revenue to date — not a projected lifetime value">
                <DataTable
                  maxHeight={360}
                  columns={[
                    { key: "customer", label: "Customer" },
                    { key: "revenue", label: "Revenue", num: true },
                    { key: "orders", label: "Orders", num: true },
                    { key: "avg_order_value", label: "Avg order", num: true },
                    { key: "first_order", label: "First order", render: (r) => (r.first_order ? r.first_order.slice(0, 10) : "—") },
                    { key: "last_order", label: "Last order", render: (r) => (r.last_order ? r.last_order.slice(0, 10) : "—") },
                  ]}
                  rows={data.customers}
                />
              </Card>
            )}

            {data.inventory && (
              <Card title="Inventory" subtitle="Turnover from on-hand units and units sold">
                <DataTable
                  columns={[
                    { key: "metric", label: "Metric" },
                    { key: "value", label: "Value", num: true },
                  ]}
                  rows={[
                    { metric: "Average inventory", value: fmt(data.inventory.average_inventory) },
                    { metric: "Units sold", value: fmt(data.inventory.units_sold) },
                    { metric: "Turnover ratio", value: fmt(data.inventory.turnover_ratio, 2) },
                    { metric: "Days of inventory", value: fmt(data.inventory.days_of_inventory, 1) },
                  ]}
                />
                <p className="small muted">{data.inventory.note}</p>
              </Card>
            )}

            {data.break_even && !data.break_even.supported && (
              <Callout tone="neutral" title="Break-even not claimed">
                {data.break_even.note}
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
