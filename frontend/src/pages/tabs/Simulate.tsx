import { useEffect, useRef, useState } from "react";
import { api } from "../../api";
import { BarChart } from "../../components/Chart";
import { Badge, Callout, Card, Caveats, DataTable, ErrorBox, Field, KpiGrid, Loading, Select, fmt, pct } from "../../components/ui";
import type { TabProps } from "./types";
import { tableOptions } from "./types";

const LEVERS = [
  { key: "price_change_pct", label: "Selling price", hint: "applied to realised revenue" },
  { key: "volume_change_pct", label: "Volume / production", hint: "applied to units and revenue" },
  { key: "cost_change_pct", label: "Operating cost", hint: "applied to observed cost" },
  { key: "wastage_change_pct", label: "Wastage / rejection", hint: "changes saleable output" },
];

export default function Simulate({ dataset, table, setTable }: TabProps) {
  const [metric, setMetric] = useState("revenue");
  const [values, setValues] = useState<Record<string, number>>({
    price_change_pct: 0,
    volume_change_pct: 0,
    cost_change_pct: 0,
    wastage_change_pct: 0,
  });
  const [result, setResult] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const initialised = useRef(false);

  // Open on a table that can actually supply a financial baseline, rather than
  // whichever table happened to be selected previously (e.g. a lookup table).
  useEffect(() => {
    if (initialised.current) return;
    initialised.current = true;
    const rolesOf = (name: string) =>
      new Set(
        (dataset.table_details?.find((t: any) => t.name === name)?.columns ?? []).map((c: any) => c.role),
      );
    const current = rolesOf(table);
    if (current.has("money") || current.has("price")) return;
    const candidate = (dataset.table_details ?? []).find((t: any) => {
      const roles = rolesOf(t.name);
      return roles.has("money") || roles.has("price");
    });
    if (candidate) setTable(candidate.name);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dataset.id]);

  async function run() {
    setBusy(true);
    setError(null);
    try {
      const response = await api.simulate(dataset.id, {
        table_name: table,
        target_metric: metric,
        assumptions: values,
        baseline: {},
      });
      setResult(response.analysis);
    } catch (err: any) {
      setError(err.message ?? "Simulation failed");
      setResult(null);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack">
      <Callout tone="gold" title="Hypothetical, not predictive">
        This is deterministic arithmetic on the observed baseline: totals multiplied by the assumptions you set. It does
        not model how price affects demand or how costs respond to volume. Results must be labelled as scenarios in any
        report.
      </Callout>

      <Card title="Assumptions">
        <div className="field-row">
          <Select label="Table" value={table} onChange={(v) => { setTable(v); setResult(null); }} options={tableOptions(dataset)} />
          <Select
            label="Metric"
            value={metric}
            onChange={(v) => { setMetric(v); setResult(null); }}
            options={[
              { value: "revenue", label: "Revenue" },
              { value: "gross_margin", label: "Gross margin" },
              { value: "contribution", label: "Contribution" },
              { value: "yield", label: "Yield per area" },
            ]}
          />
        </div>

        <div className="stack" style={{ marginTop: 16 }}>
          {LEVERS.map((lever) => (
            <div key={lever.key} className="field-row" style={{ gridTemplateColumns: "1.2fr 2fr 130px" }}>
              <div>
                <strong>{lever.label}</strong>
                <div className="small muted">{lever.hint}</div>
              </div>
              <input
                type="range"
                min={-50}
                max={50}
                step={1}
                value={values[lever.key]}
                onChange={(e) => setValues((v) => ({ ...v, [lever.key]: Number(e.target.value) }))}
              />
              <Field label="Change %">
                <input
                  type="number"
                  min={-80}
                  max={80}
                  value={values[lever.key]}
                  onChange={(e) => setValues((v) => ({ ...v, [lever.key]: Number(e.target.value) }))}
                />
              </Field>
            </div>
          ))}
        </div>

        <div className="row" style={{ marginTop: 14 }}>
          <button className="btn btn-primary" onClick={run} disabled={busy}>
            {busy ? <span className="spinner" /> : null} Run scenario
          </button>
          <button
            className="btn btn-ghost"
            onClick={() => setValues({ price_change_pct: 0, volume_change_pct: 0, cost_change_pct: 0, wastage_change_pct: 0 })}
          >
            Reset levers
          </button>
        </div>
        {error && <ErrorBox message={error} />}
        {busy && <Loading label="Computing scenario and sensitivity…" />}
      </Card>

      {result && (
        <>
          <Card
            title={`${result.target_metric.replace("_", " ")} scenario`}
            subtitle={result.method}
            actions={<Badge tone={result.delta.absolute >= 0 ? "accent" : "danger"}>{result.delta.absolute >= 0 ? "improves" : "reduces"} by {fmt(Math.abs(result.delta.absolute))}</Badge>}
          >
            <KpiGrid
              items={[
                { key: "base", label: "Baseline", value: result.baseline.value, basis: "observed data" },
                { key: "scenario", label: "Scenario", value: result.scenario.value, basis: "after assumptions" },
                {
                  key: "delta",
                  label: "Absolute change",
                  value: result.delta.absolute,
                  basis: result.delta.pct !== null ? `${pct(result.delta.pct)} relative change` : "no baseline",
                },
                { key: "price", label: "Unit price assumed", value: result.baseline.unit_price, basis: "baseline realised price" },
                { key: "waste", label: "Baseline wastage", value: result.baseline.wastage_rate, format: "percent", basis: "rejected / produced" },
                { key: "revenue", label: "Baseline revenue", value: result.baseline.revenue, basis: "sum of revenue" },
              ]}
            />
            <Callout tone="neutral" title="Formula with your numbers">
              <span className="mono">{result.formula}</span>
            </Callout>
            <p>{result.interpretation}</p>
            {result.filters?.length > 0 && (
              <p className="small muted">Filters applied: {result.filters.join("; ")}</p>
            )}
          </Card>

          <div className="grid-2">
            <Card title="Sensitivity (one lever at a time)" subtitle="Each lever varied from −20% to +20%; others held at your assumptions">
              <BarChart
                labels={result.sensitivity.map((s: any) => s.label)}
                values={result.sensitivity.map((s: any) => s.swing)}
                horizontal
                height={220}
                yTitle="Lever"
                xTitle="Swing in the metric"
                color="#b8862f"
              />
              <DataTable
                columns={[
                  { key: "label", label: "Lever" },
                  { key: "impact_low", label: "At −20%", num: true },
                  { key: "impact_high", label: "At +20%", num: true },
                  { key: "swing", label: "Swing", num: true },
                ]}
                rows={result.sensitivity}
              />
            </Card>

            <Card title="Assumption audit" subtitle="What the simulation used, and what it cannot know">
              <DataTable
                columns={[
                  { key: "key", label: "Assumption" },
                  { key: "value", label: "Change", num: true, render: (r) => `${r.value > 0 ? "+" : ""}${fmt(r.value, 1)}%` },
                ]}
                rows={Object.entries(result.assumptions).map(([key, value]) => ({ key, value }))}
              />
              <div className="raw-json" style={{ marginTop: 12 }}>
                scenario revenue = {fmt(result.scenario.revenue)} · scenario cost = {fmt(result.scenario.cost)} · scenario units = {fmt(result.scenario.units)}
                <br />
                served wastage = {result.scenario.wastage_rate === null ? "n/a" : pct(result.scenario.wastage_rate)}
              </div>
              <Caveats items={result.caveats} />
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
