import { useState } from "react";
import { api } from "../../api";
import { BarChart, HistogramChart, LineChart, ScatterChart } from "../../components/Chart";
import { Badge, Callout, Card, Caveats, DataTable, Empty, ErrorBox, KpiGrid, Loading, Select, StateBlock, fmt, pct, useAsync } from "../../components/ui";
import type { TabProps } from "./types";
import { columnOptions, columnsOf, dateColumns, numericColumns } from "./types";

export default function Explore({ dataset, table }: TabProps) {
  const columns = columnsOf(dataset, table);
  const numeric = numericColumns(dataset, table);
  const dates = dateColumns(dataset, table);
  const categorical = columns.filter((c: any) => ["category", "text", "crop", "customer", "segment", "grade", "boolean", "identifier"].includes(c.role));
  const overview = useAsync(() => api.edaOverview(dataset.id, table), [dataset.id, table]);
  const correlation = useAsync(() => api.correlation(dataset.id, table), [dataset.id, table]);

  const [uniCol, setUniCol] = useState("");
  const [x, setX] = useState("");
  const [y, setY] = useState("");
  const [measure, setMeasure] = useState("");
  const [group, setGroup] = useState("");
  const [dateCol, setDateCol] = useState("");
  const [freq, setFreq] = useState("ME");
  const [agg, setAgg] = useState("sum");

  const effectiveUni = uniCol || numeric[0]?.name || columns[0]?.name || "";
  const effectiveX = x || numeric[0]?.name || "";
  const effectiveY = y || numeric[1]?.name || "";
  const effectiveMeasure = measure || numeric[0]?.name || "";
  const effectiveGroup = group || categorical[0]?.name || "";
  const effectiveDate = dateCol || dates[0]?.name || "";

  const univariate = useAsync(
    () => (effectiveUni ? api.univariate(dataset.id, table, effectiveUni) : Promise.resolve(null)),
    [dataset.id, table, effectiveUni]
  );
  const bivariate = useAsync(
    () => (effectiveX && effectiveY && effectiveX !== effectiveY ? api.bivariate(dataset.id, table, effectiveX, effectiveY) : Promise.resolve(null)),
    [dataset.id, table, effectiveX, effectiveY]
  );
  const groups = useAsync(
    () => (effectiveMeasure && effectiveGroup ? api.groups(dataset.id, table, effectiveMeasure, effectiveGroup) : Promise.resolve(null)),
    [dataset.id, table, effectiveMeasure, effectiveGroup]
  );
  const temporal = useAsync(
    () => (effectiveDate && effectiveMeasure ? api.temporal(dataset.id, table, effectiveDate, effectiveMeasure, freq, agg) : Promise.resolve(null)),
    [dataset.id, table, effectiveDate, effectiveMeasure, freq, agg]
  );

  const uni = univariate.data?.analysis;
  const bi = bivariate.data?.analysis;
  const grp = groups.data?.analysis;
  const tmp = temporal.data?.analysis;
  const corr = correlation.data?.analysis;

  return (
    <div className="stack">
      <Card title="What this table supports" subtitle="Analyses are selected from the variable types actually present, not from a fixed template">
        <StateBlock loading={overview.loading} error={overview.error} label="Profiling variables…">
          {overview.data && (
            <>
              <div className="kpi-grid">
                {Object.entries(overview.data.overview.variable_mix).map(([key, value]) => (
                  <div className="kpi" key={key}>
                    <div className="kpi-label">{key}</div>
                    <div className="kpi-value">{String(value)}</div>
                    <div className="kpi-unit">variables</div>
                  </div>
                ))}
                <div className="kpi">
                  <div className="kpi-label">Duplicate rows</div>
                  <div className="kpi-value">{overview.data.overview.duplicate_rows}</div>
                  <div className="kpi-unit">exact duplicates</div>
                </div>
              </div>
              <p style={{ marginTop: 14 }}>{overview.data.overview.interpretation}</p>
              <div className="row">
                {overview.data.overview.high_missing_columns?.length > 0 && (
                  <Badge tone="gold">{overview.data.overview.high_missing_columns.length} column(s) &gt; 20% missing</Badge>
                )}
                {overview.data.overview.suggestions?.map((s: any, i: number) => (
                  <Badge key={i} tone="neutral">{s.question}</Badge>
                ))}
              </div>
            </>
          )}
        </StateBlock>
      </Card>

      <Card
        title="Distribution"
        subtitle="Univariate statistics with an interpretation and explicit caveats"
        actions={<Select label="" value={effectiveUni} onChange={setUniCol} options={columnOptions(columns)} />}
      >
        <StateBlock loading={univariate.loading} error={univariate.error} label="Summarising distribution…">
          {uni && (
            <div className="stack">
              <KpiGrid
                items={
                  uni.kind === "numeric"
                    ? [
                        { key: "mean", label: "Mean", value: uni.stats.mean, basis: `n = ${uni.stats.count}` },
                        { key: "median", label: "Median", value: uni.stats.median, basis: "50th percentile" },
                        { key: "std", label: "Std deviation", value: uni.stats.std, basis: `CV ${pct(uni.stats.coefficient_of_variation)}` },
                        { key: "min", label: "Minimum", value: uni.stats.min },
                        { key: "max", label: "Maximum", value: uni.stats.max },
                        { key: "skew", label: "Skewness", value: uni.stats.skew, basis: "0 = symmetric" },
                        { key: "outliers", label: "IQR outliers", value: uni.box.outlier_count, basis: "flagged, not removed" },
                        { key: "missing", label: "Missing", value: uni.missing_pct, format: "percent" },
                      ]
                    : [
                        { key: "distinct", label: "Distinct values", value: uni.stats.distinct },
                        { key: "top", label: "Most frequent", value: uni.stats.top },
                        { key: "topshare", label: "Top share", value: uni.stats.top_count, basis: `${uni.stats.top_count} records` },
                        { key: "entropy", label: "Entropy (bits)", value: uni.stats.entropy_bits },
                        { key: "missing", label: "Missing", value: uni.missing_pct, format: "percent" },
                      ]
                }
              />
              {uni.kind === "numeric" ? (
                <HistogramChart bins={uni.histogram} />
              ) : (
                <BarChart labels={uni.frequencies.map((f: any) => f.value)} values={uni.frequencies.map((f: any) => f.count)} yTitle="Records" />
              )}
              <Callout tone="neutral">{uni.interpretation}</Callout>
              <Caveats items={uni.caveats} />
            </div>
          )}
        </StateBlock>
      </Card>

      <Card
        title="Relationships"
        subtitle="Pairwise association: inspect the scatter before trusting a coefficient"
        actions={
          <div className="row">
            <select value={effectiveX} onChange={(e) => setX(e.target.value)} style={{ width: 150 }}>
              {columnOptions(numeric).map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
            <span className="muted">vs</span>
            <select value={effectiveY} onChange={(e) => setY(e.target.value)} style={{ width: 150 }}>
              {columnOptions(numeric).map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          </div>
        }
      >
        {effectiveX === effectiveY ? (
          <Empty title="Pick two different numeric columns" />
        ) : (
          <StateBlock loading={bivariate.loading} error={bivariate.error} label="Estimating association…">
            {bi && (
              <div className="stack">
                <div className="kpi-grid">
                  <div className="kpi"><div className="kpi-label">Pearson r</div><div className="kpi-value">{fmt(bi.pearson.r, 3)}</div><div className="kpi-unit">p = {bi.pearson.p_value.toExponential(2)}</div></div>
                  <div className="kpi"><div className="kpi-label">Spearman ρ</div><div className="kpi-value">{fmt(bi.spearman.rho, 3)}</div><div className="kpi-unit">rank-based</div></div>
                  <div className="kpi"><div className="kpi-label">R²</div><div className="kpi-value">{pct(bi.linear_fit.r_squared, 1)}</div><div className="kpi-unit">shared linear variance</div></div>
                  <div className="kpi"><div className="kpi-label">Observations</div><div className="kpi-value">{bi.n.toLocaleString()}</div><div className="kpi-unit">complete pairs</div></div>
                </div>
                <ScatterChart x={bi.points.x} y={bi.points.y} xTitle={effectiveX} yTitle={effectiveY} />
                <Callout>{bi.interpretation}</Callout>
                <Caveats items={bi.caveats} />
              </div>
            )}
          </StateBlock>
        )}
      </Card>

      <Card title="Correlation matrix" subtitle="Colour intensity shows association strength; check VIF before regression">
        <StateBlock loading={correlation.loading} error={correlation.error} label="Computing correlations…">
          {corr && (
            <>
              <div className="table-wrap" style={{ maxHeight: 460 }}>
                <table className="data matrix">
                  <thead>
                    <tr>
                      <th></th>
                      {corr.columns.map((c: string) => <th key={c} style={{ writingMode: "vertical-rl", transform: "rotate(180deg)" }}>{c}</th>)}
                    </tr>
                  </thead>
                  <tbody>
                    {corr.matrix.map((row: number[], i: number) => (
                      <tr key={i}>
                        <th style={{ textAlign: "left" }}>{corr.columns[i]}</th>
                        {row.map((value: number, j: number) => (
                          <td key={j} title={`${corr.columns[i]} vs ${corr.columns[j]}: ${value}`} style={{ background: `rgba(62,124,89,${Math.min(0.85, Math.abs(value))})`, color: Math.abs(value) > 0.55 ? "#fff" : "var(--ink)" }}>
                            {value.toFixed(2)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Callout tone="neutral">{corr.interpretation}</Callout>
              <Caveats items={corr.caveats} />
            </>
          )}
        </StateBlock>
      </Card>

      <div className="grid-2">
        <Card
          title="Group comparison"
          subtitle="Totals and averages by category, with a one-way ANOVA when estimable"
          actions={
            <div className="row">
              <select value={effectiveMeasure} onChange={(e) => setMeasure(e.target.value)} style={{ width: 140 }}>
                {columnOptions(numeric).map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
              </select>
              <select value={effectiveGroup} onChange={(e) => setGroup(e.target.value)} style={{ width: 140 }}>
                {columnOptions(categorical).map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
              </select>
            </div>
          }
        >
          <StateBlock loading={groups.loading} error={groups.error} label="Comparing groups…">
            {grp && (
              <div className="stack-sm">
                <BarChart labels={grp.groups.map((g: any) => String(g[grp.group]))} values={grp.groups.map((g: any) => g.sum)} yTitle={`Total ${grp.measure}`} />
                <DataTable
                  columns={[
                    { key: "name", label: "Group", render: (r) => String(r[grp.group]) },
                    { key: "count", label: "n", num: true },
                    { key: "mean", label: "Mean", num: true },
                    { key: "median", label: "Median", num: true },
                    { key: "sum", label: "Total", num: true },
                    { key: "std", label: "SD", num: true },
                  ]}
                  rows={grp.groups}
                />
                <Callout tone="neutral">{grp.interpretation}</Callout>
              </div>
            )}
          </StateBlock>
        </Card>

        <Card
          title="Time series"
          subtitle="Aggregated trend with a moving average and indicative change points"
          actions={
            <div className="row">
              <select value={effectiveDate} onChange={(e) => setDateCol(e.target.value)} style={{ width: 130 }}>
                {columnOptions(dates).map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
              </select>
              <select value={freq} onChange={(e) => setFreq(e.target.value)} style={{ width: 100 }}>
                <option value="D">Daily</option>
                <option value="W">Weekly</option>
                <option value="ME">Monthly</option>
                <option value="QE">Quarterly</option>
                <option value="YE">Yearly</option>
              </select>
              <select value={agg} onChange={(e) => setAgg(e.target.value)} style={{ width: 90 }}>
                <option value="sum">Sum</option>
                <option value="mean">Mean</option>
              </select>
            </div>
          }
        >
          {!effectiveDate ? (
            <Empty title="No date column detected">
              <p className="muted">Parse a date column in Data &amp; cleaning, or map a column to role “date”.</p>
            </Empty>
          ) : (
            <StateBlock loading={temporal.loading} error={temporal.error} label="Building time series…">
              {tmp && (
                <div className="stack-sm">
                  <LineChart
                    x={tmp.points.map((p: any) => p.date.slice(0, 10))}
                    series={[
                      { name: tmp.measure, values: tmp.points.map((p: any) => p.value) },
                      { name: "Moving average", values: tmp.points.map((p: any) => p.moving_average), color: "#b8862f", dash: "dot" },
                    ]}
                    yTitle={tmp.measure}
                  />
                  <div className="row">
                    <Badge>{tmp.summary.periods} periods</Badge>
                    <Badge tone={tmp.summary.change_pct >= 0 ? "accent" : "danger"}>change {pct(tmp.summary.change_pct)}</Badge>
                    <Badge tone="neutral">volatility {pct(tmp.summary.volatility)}</Badge>
                    {tmp.summary.autocorrelation_lag1 !== null && <Badge tone="neutral">autocorr lag-1 {fmt(tmp.summary.autocorrelation_lag1, 2)}</Badge>}
                  </div>
                  <Callout tone="neutral">{tmp.interpretation}</Callout>
                  {tmp.seasonality.length > 0 && (
                    <BarChart
                      labels={tmp.seasonality.map((s: any) => s.month)}
                      values={tmp.seasonality.map((s: any) => s.index - 100)}
                      yTitle="% vs average by month"
                      color="#b8862f"
                      height={200}
                    />
                  )}
                  <Caveats items={tmp.caveats} />
                </div>
              )}
            </StateBlock>
          )}
        </Card>
      </div>

      {overview.loading && <Loading />}
      {overview.error && <ErrorBox message={overview.error} />}
    </div>
  );
}
