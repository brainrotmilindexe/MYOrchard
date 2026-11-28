import { useMemo, useState } from "react";
import { api } from "../../api";
import { ScatterChart } from "../../components/Chart";
import { Badge, Callout, Card, Caveats, DataTable, Empty, ErrorBox, Field, Loading, Select, fmt, pct } from "../../components/ui";
import type { TabProps } from "./types";
import { columnOptions, columnsOf, numericColumns } from "./types";

const TESTS = [
  { value: "auto", label: "Auto-select (recommended)" },
  { value: "one_sample_ttest", label: "One-sample t-test" },
  { value: "welch_ttest", label: "Welch two-sample t-test" },
  { value: "two_sample_ttest", label: "Student two-sample t-test" },
  { value: "mann_whitney", label: "Mann-Whitney U" },
  { value: "anova", label: "One-way ANOVA" },
  { value: "kruskal", label: "Kruskal-Wallis" },
  { value: "chi_square", label: "Chi-square independence" },
  { value: "correlation", label: "Correlation significance" },
];

export default function Statistics({ dataset, table }: TabProps) {
  const columns = columnsOf(dataset, table);
  const numeric = numericColumns(dataset, table);
  const categorical = columns.filter((c: any) => c.role !== "date" && !numeric.some((n: any) => n.name === c.name));

  const [test, setTest] = useState("auto");
  const [measure, setMeasure] = useState("");
  const [group, setGroup] = useState("");
  const [mu, setMu] = useState(0);
  const [testResult, setTestResult] = useState<any>(null);
  const [testBusy, setTestBusy] = useState(false);
  const [testError, setTestError] = useState<string | null>(null);

  const [target, setTarget] = useState("");
  const [predictors, setPredictors] = useState<string[]>([]);
  const [regResult, setRegResult] = useState<any>(null);
  const [regBusy, setRegBusy] = useState(false);
  const [regError, setRegError] = useState<string | null>(null);

  const usablePredictors = useMemo(
    () => columns.filter((c: any) => c.name !== target && (numeric.some((n: any) => n.name === c.name) || ["category", "crop", "segment", "grade", "boolean", "customer"].includes(c.role))),
    [columns, numeric, target]
  );

  async function runTest() {
    setTestBusy(true);
    setTestError(null);
    try {
      const result = await api.statsTest(dataset.id, {
        table_name: table,
        test,
        measure: measure || null,
        group: group || null,
        group_b: null,
        mu,
        alpha: 0.05,
      });
      setTestResult(result.analysis);
    } catch (err: any) {
      setTestError(err.message ?? "Test failed");
      setTestResult(null);
    } finally {
      setTestBusy(false);
    }
  }

  async function runRegression() {
    setRegBusy(true);
    setRegError(null);
    try {
      const result = await api.regression(dataset.id, {
        table_name: table,
        target,
        predictors,
        include_intercept: true,
      });
      setRegResult(result.analysis);
    } catch (err: any) {
      setRegError(err.message ?? "Regression failed");
      setRegResult(null);
    } finally {
      setRegBusy(false);
    }
  }

  return (
    <div className="stack">
      <Callout tone="neutral">
        Significance is not importance. Every result reports its effect size, assumption checks and limitations, and
        no observational result is described as a causal effect.
      </Callout>

      <Card title="Hypothesis test" subtitle="Pick variables; the platform selects and justifies an appropriate test">
        <div className="field-row">
          <Select label="Test" value={test} onChange={setTest} options={TESTS} />
          <Select label="Numeric measure" value={measure} onChange={setMeasure} options={columnOptions(numeric)} placeholder="None" />
          <Select label="Grouping column" value={group} onChange={setGroup} options={columnOptions(categorical)} placeholder="None" />
          <Field label="Hypothesised mean (one-sample)">
            <input type="number" value={mu} onChange={(e) => setMu(Number(e.target.value))} />
          </Field>
          <button className="btn btn-primary" onClick={runTest} disabled={testBusy || (!measure && !group)}>
            {testBusy ? <span className="spinner" /> : null} Run test
          </button>
        </div>
        {testError && <ErrorBox message={testError} />}
        {testBusy && <Loading label="Running test and assumption checks…" />}

        {testResult && (
          <div className="stack" style={{ marginTop: 16 }}>
            <div className="row">
              <h3 style={{ margin: 0 }}>{testResult.label}</h3>
              <Badge tone={testResult.significant ? "accent" : "neutral"}>
                p = {testResult.p_value < 0.0001 ? "<0.0001" : testResult.p_value.toFixed(4)}
              </Badge>
              <Badge tone={testResult.significant ? "gold" : "neutral"}>
                {testResult.significant ? "statistically detectable at α = 0.05" : "not statistically detectable"}
              </Badge>
              {testResult.effect_size?.value !== null && testResult.effect_size?.value !== undefined && (
                <Badge tone="neutral">
                  {testResult.effect_size.name}: {fmt(testResult.effect_size.value, 3)}
                </Badge>
              )}
            </div>
            <p className="muted small" style={{ margin: 0 }}><strong>Purpose.</strong> {testResult.purpose}</p>
            <p className="muted small" style={{ margin: 0 }}><strong>Why appropriate.</strong> {testResult.why_appropriate}</p>
            <div className="kpi-grid">
              <div className="kpi"><div className="kpi-label">Test statistic</div><div className="kpi-value">{fmt(testResult.statistic, 3)}</div><div className="kpi-unit">{testResult.label}</div></div>
              <div className="kpi"><div className="kpi-label">p-value</div><div className="kpi-value">{testResult.p_value < 0.0001 ? "<0.0001" : testResult.p_value.toFixed(4)}</div><div className="kpi-unit">α = {testResult.alpha}</div></div>
              {testResult.details?.n !== undefined && (
                <div className="kpi"><div className="kpi-label">Observations</div><div className="kpi-value">{Number(testResult.details.n).toLocaleString()}</div><div className="kpi-unit">in the test</div></div>
              )}
              {testResult.effect_size?.value !== null && testResult.effect_size?.value !== undefined && (
                <div className="kpi"><div className="kpi-label">Effect size</div><div className="kpi-value">{fmt(testResult.effect_size.value, 3)}</div><div className="kpi-unit">{testResult.effect_size.name}</div></div>
              )}
            </div>
            <Callout>{testResult.interpretation}</Callout>
            <div>
              <h4>Assumption checks</h4>
              <p className="small muted">{testResult.assumption_summary}</p>
              <DataTable
                columns={[
                  { key: "name", label: "Assumption" },
                  { key: "test", label: "Check" },
                  { key: "statistic", label: "Statistic", num: true },
                  { key: "p", label: "p", num: true, render: (r) => (r.p_value === null || r.p_value === undefined ? "—" : fmt(r.p_value, 4)) },
                  {
                    key: "met",
                    label: "Verdict",
                    render: (r) => (
                      <Badge tone={r.assumption_met === true ? "accent" : r.assumption_met === false ? "danger" : "neutral"}>
                        {r.assumption_met === true ? "met" : r.assumption_met === false ? "not met" : "not assessed"}
                      </Badge>
                    ),
                  },
                  { key: "note", label: "Note" },
                ]}
                rows={Object.entries(testResult.assumptions ?? {}).map(([name, check]: [string, any]) => ({ name, ...check }))}
              />
            </div>
            <Caveats items={testResult.limitations} />
          </div>
        )}
      </Card>

      <Card title="Linear regression (OLS)" subtitle="Coefficients, confidence intervals, VIF and residual diagnostics">
        <div className="field-row">
          <Select label="Target (numeric)" value={target} onChange={(v) => { setTarget(v); setPredictors([]); }} options={columnOptions(numeric)} placeholder="Choose a target" />
          <button className="btn btn-primary" onClick={runRegression} disabled={regBusy || !target || predictors.length === 0}>
            {regBusy ? <span className="spinner" /> : null} Fit model
          </button>
        </div>
        <div style={{ marginTop: 12 }}>
          <div className="small muted" style={{ marginBottom: 6 }}>Predictors</div>
          <div className="pill-list">
            {usablePredictors.map((col: any) => {
              const active = predictors.includes(col.name);
              return (
                <button
                  key={col.name}
                  className="btn btn-sm"
                  style={active ? { background: "var(--accent-soft)", borderColor: "#cfe0d4", color: "var(--brand)" } : undefined}
                  onClick={() => setPredictors((p) => (active ? p.filter((n) => n !== col.name) : [...p, col.name]))}
                >
                  {col.name}
                </button>
              );
            })}
          </div>
        </div>
        {regError && <ErrorBox message={regError} />}
        {regBusy && <Loading label="Fitting OLS and running diagnostics…" />}

        {regResult && (
          <div className="stack" style={{ marginTop: 16 }}>
            <div className="kpi-grid">
              <div className="kpi"><div className="kpi-label">R²</div><div className="kpi-value">{pct(regResult.r_squared)}</div><div className="kpi-unit">variance explained</div></div>
              <div className="kpi"><div className="kpi-label">Adjusted R²</div><div className="kpi-value">{pct(regResult.adj_r_squared)}</div><div className="kpi-unit">penalised for predictors</div></div>
              <div className="kpi"><div className="kpi-label">F statistic</div><div className="kpi-value">{fmt(regResult.f_statistic, 2)}</div><div className="kpi-unit">p = {regResult.f_p_value.toExponential(2)}</div></div>
              <div className="kpi"><div className="kpi-label">Observations</div><div className="kpi-value">{regResult.n.toLocaleString()}</div><div className="kpi-unit">complete rows</div></div>
            </div>
            <Callout>{regResult.interpretation}</Callout>
            <div>
              <h4>Coefficients</h4>
              <DataTable
                columns={[
                  { key: "variable", label: "Term" },
                  { key: "coefficient", label: "Coefficient", num: true },
                  { key: "std_error", label: "Std error", num: true },
                  { key: "t_value", label: "t", num: true },
                  { key: "p_value", label: "p", num: true },
                  { key: "ci", label: "95% CI", render: (r) => `${fmt(r.ci_low, 3)} → ${fmt(r.ci_high, 3)}` },
                  { key: "sig", label: "", render: (r) => (r.significant ? <Badge tone="accent">significant</Badge> : null) },
                ]}
                rows={regResult.coefficients}
              />
            </div>
            <div className="grid-2">
              <div>
                <h4>Diagnostics</h4>
                <DataTable
                  columns={[
                    { key: "name", label: "Diagnostic" },
                    { key: "value", label: "Value", num: true },
                    { key: "note", label: "Reading" },
                  ]}
                  rows={[
                    { name: "Residual SD", value: fmt(regResult.diagnostics.residual_std, 3), note: "typical size of unexplained error" },
                    { name: "Durbin-Watson", value: fmt(regResult.diagnostics.durbin_watson, 2), note: "≈2 suggests no strong autocorrelation" },
                    { name: "Shapiro-Wilk p", value: fmt(regResult.diagnostics.shapiro_p, 4), note: "residual normality" },
                    { name: "Breusch-Pagan p", value: fmt(regResult.diagnostics.breusch_pagan?.p_value, 4), note: "constant variance" },
                    { name: "High VIF terms", value: regResult.diagnostics.high_vif?.length ?? 0, note: "VIF > 5 indicates collinearity" },
                  ]}
                />
                <h4 style={{ marginTop: 14 }}>VIF</h4>
                <DataTable columns={[{ key: "variable", label: "Term" }, { key: "vif", label: "VIF", num: true }]} rows={regResult.vif} />
              </div>
              <div>
                <h4>Residuals vs fitted</h4>
                <ScatterChart
                  x={regResult.residual_plot.fitted}
                  y={regResult.residual_plot.residuals}
                  xTitle="Fitted value"
                  yTitle="Residual"
                />
                <p className="small muted">
                  A random cloud around zero supports the linear model; a funnel or curve indicates heteroscedasticity or
                  non-linearity.
                </p>
              </div>
            </div>
            {regResult.encoding_notes?.length > 0 && (
              <Callout tone="neutral" title="Categorical encoding">
                {regResult.encoding_notes.join(" ")}
              </Callout>
            )}
            <Caveats items={regResult.limitations} />
          </div>
        )}
        {!target && <Empty title="Choose a target to begin" />}
      </Card>
    </div>
  );
}
