import { useMemo, useState } from "react";
import { api } from "../../api";
import { BarChart, GroupedScatter, LineChart, ScatterChart } from "../../components/Chart";
import { Badge, Callout, Card, Caveats, DataTable, Empty, ErrorBox, Field, Loading, Select, StateBlock, fmt, pct, useAsync } from "../../components/ui";
import type { TabProps } from "./types";
import { columnOptions, columnsOf, dateColumns, numericColumns } from "./types";

const TASKS = [
  { value: "regression", label: "Regression — predict a number" },
  { value: "classification", label: "Classification — predict a class" },
  { value: "forecast", label: "Forecast — future values of a time series" },
  { value: "clustering", label: "Clustering — segment records" },
  { value: "anomaly", label: "Anomaly detection — flag unusual records" },
];

const ALGOS: Record<string, { value: string; label: string }[]> = {
  regression: [
    { value: "random_forest", label: "Random forest" },
    { value: "gradient_boosting", label: "Gradient boosting" },
    { value: "linear_regression", label: "Linear regression" },
    { value: "ridge", label: "Ridge" },
    { value: "lasso", label: "Lasso" },
    { value: "decision_tree", label: "Decision tree" },
  ],
  classification: [
    { value: "random_forest", label: "Random forest" },
    { value: "gradient_boosting", label: "Gradient boosting" },
    { value: "logistic", label: "Logistic regression" },
    { value: "decision_tree", label: "Decision tree" },
  ],
  clustering: [
    { value: "kmeans", label: "K-means" },
    { value: "hierarchical", label: "Hierarchical (Ward)" },
    { value: "dbscan", label: "DBSCAN" },
  ],
  anomaly: [{ value: "isolation_forest", label: "Isolation Forest" }],
  forecast: [
    { value: "auto", label: "Auto-select by hold-out error" },
    { value: "naive", label: "Naive baseline" },
    { value: "seasonal_naive", label: "Seasonal naive" },
    { value: "moving_average", label: "Moving average" },
    { value: "exponential_smoothing", label: "Holt-Winters exponential smoothing" },
    { value: "arima", label: "ARIMA(1,1,1)" },
    { value: "gradient_boosting", label: "Gradient boosting on lags" },
  ],
};

export default function Models({ dataset, table }: TabProps) {
  const columns = columnsOf(dataset, table);
  const numeric = numericColumns(dataset, table);
  const dates = dateColumns(dataset, table);

  const [task, setTask] = useState("regression");
  const [target, setTarget] = useState("");
  const [features, setFeatures] = useState<string[]>([]);
  const [algorithm, setAlgorithm] = useState("random_forest");
  const [timeColumn, setTimeColumn] = useState("");
  const [horizon, setHorizon] = useState(6);
  const [clusters, setClusters] = useState(3);
  const [testFraction, setTestFraction] = useState(0.25);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<any>(null);
  const [runsVersion, setRunsVersion] = useState(0);
  const runs = useAsync(() => api.models(dataset.id), [dataset.id, runsVersion]);

  const [predictText, setPredictText] = useState("");
  const [predictions, setPredictions] = useState<any>(null);
  const [predictError, setPredictError] = useState<string | null>(null);

  const mlInfo = useAsync(() => api.mlSuggestions(dataset.id, table), [dataset.id, table]);

  const featureChoices = useMemo(
    () => columns.filter((c: any) => c.name !== target && c.name !== timeColumn),
    [columns, target, timeColumn]
  );
  const targetChoices = task === "classification"
    ? columns.filter((c: any) => ["category", "grade", "boolean", "segment", "text"].includes(c.role) || (c.missing_pct ?? 0) < 40)
    : task === "forecast"
    ? numeric
    : numeric;

  function reset() {
    setResult(null);
    setError(null);
    setPredictions(null);
  }

  async function train() {
    setBusy(true);
    setError(null);
    setPredictions(null);
    try {
      const payload: Record<string, any> = {
        table_name: table,
        task,
        target: task === "clustering" || task === "anomaly" ? null : target,
        features: features.length ? features : numeric.map((c: any) => c.name).slice(0, 8),
        algorithm,
        time_column: task === "forecast" ? timeColumn : timeColumn || null,
        horizon,
        test_fraction: testFraction,
        n_clusters: clusters,
      };
      const response = await api.train(dataset.id, payload);
      setResult({ ...response.result, __runId: response.run.id });
      setRunsVersion((v) => v + 1);
    } catch (err: any) {
      setError(err.message ?? "Training failed");
    } finally {
      setBusy(false);
    }
  }

  async function predict() {
    setPredictError(null);
    try {
      const records = JSON.parse(predictText);
      if (!Array.isArray(records)) throw new Error("Provide a JSON array of records");
      const response = await api.predict(dataset.id, result.__runId, records);
      setPredictions(response);
    } catch (err: any) {
      setPredictError(err.message ?? "Prediction failed");
    }
  }

  function loadRun(run: any) {
    setResult({
      ...(run.diagnostics ?? {}),
      task: run.task,
      algorithm: run.algorithm,
      target: run.target,
      features: run.features,
      metrics: run.metrics,
      interpretation: run.notes,
      __runId: run.id,
      __createdAt: run.created_at,
    });
    setPredictText(JSON.stringify([Object.fromEntries((run.features ?? []).map((f: string) => [f, 0]))], null, 2));
  }

  const showTarget = task === "regression" || task === "classification" || task === "forecast";

  return (
    <div className="stack">
      <Callout tone="neutral">
        A model must earn its complexity: every supervised run is compared against a naive baseline, evaluated on data it
        never saw, and cross-validated. Time-based splits are used when a time column is supplied, and forecasting builds
        features only from past values. Unsupported requests are refused rather than faked.
      </Callout>

      <Card title="Configure experiment">
        <div className="field-row">
          <Select label="Task" value={task} onChange={(v) => { setTask(v); reset(); setAlgorithm(ALGOS[v][0].value); }} options={TASKS} />
          <Select label="Algorithm" value={algorithm} onChange={setAlgorithm} options={ALGOS[task]} />
          {showTarget && (
            <Select label={task === "forecast" ? "Value to forecast" : "Target"} value={target} onChange={setTarget} options={columnOptions(targetChoices)} placeholder="Choose a target" />
          )}
          {task === "forecast" && (
            <Select label="Time column" value={timeColumn} onChange={setTimeColumn} options={columnOptions(dates)} placeholder="Choose a date column" />
          )}
          {task === "forecast" && (
            <Field label="Horizon (periods)">
              <input type="number" min={1} max={24} value={horizon} onChange={(e) => setHorizon(Number(e.target.value))} />
            </Field>
          )}
          {task === "clustering" && (
            <Field label="Clusters (k)">
              <input type="number" min={2} max={12} value={clusters} onChange={(e) => setClusters(Number(e.target.value))} />
            </Field>
          )}
          {task !== "forecast" && (
            <Field label="Test fraction">
              <input type="number" step="0.05" min={0.1} max={0.5} value={testFraction} onChange={(e) => setTestFraction(Number(e.target.value))} />
            </Field>
          )}
        </div>

        {(task === "regression" || task === "classification") && (
          <div style={{ marginTop: 12 }}>
            <div className="small muted" style={{ marginBottom: 6 }}>
              Features {features.length ? `(${features.length} selected)` : "(defaults to numeric columns)"}
            </div>
            <div className="pill-list">
              {featureChoices.map((col: any) => {
                const active = features.includes(col.name);
                return (
                  <button
                    key={col.name}
                    className="btn btn-sm"
                    style={active ? { background: "var(--accent-soft)", borderColor: "#cfe0d4", color: "var(--brand)" } : undefined}
                    onClick={() => setFeatures((p) => (active ? p.filter((n) => n !== col.name) : [...p, col.name]))}
                  >
                    {col.name}
                  </button>
                );
              })}
            </div>
          </div>
        )}

        <div className="row" style={{ marginTop: 14 }}>
          <button className="btn btn-primary" onClick={train} disabled={busy || (showTarget && !target) || (task === "forecast" && !timeColumn)}>
            {busy ? <span className="spinner" /> : null} Train and evaluate
          </button>
          {mlInfo.data && (
            <span className="small muted">
              {mlInfo.data.rows.toLocaleString()} rows · {mlInfo.data.numeric.length} numeric · {mlInfo.data.categorical.length} categorical
              {!mlInfo.data.enough_rows_for_modelling && " · too few rows for responsible modelling"}
            </span>
          )}
        </div>
        {error && <ErrorBox message={error} />}
        {busy && <Loading label="Fitting, validating and explaining the model…" />}
      </Card>

      {result && (
        <>
          <Card
            title={`${result.task} · ${result.algorithm}`}
            subtitle={result.target ? `Target: ${result.target} · ${result.validation ?? "hold-out"} validation` : `${result.features?.length ?? 0} features`}
            actions={<Badge tone="accent">{result.metrics ? "evaluated" : "complete"}</Badge>}
          >
            {result.task === "regression" && (
              <div className="stack">
                <div className="kpi-grid">
                  {result.metrics.r2 !== undefined && <div className="kpi"><div className="kpi-label">R² (test)</div><div className="kpi-value">{fmt(result.metrics.r2, 3)}</div><div className="kpi-unit">variance explained</div></div>}
                  {result.metrics.mae !== undefined && <div className="kpi"><div className="kpi-label">MAE</div><div className="kpi-value">{fmt(result.metrics.mae)}</div><div className="kpi-unit">typical absolute error</div></div>}
                  {result.metrics.rmse !== undefined && <div className="kpi"><div className="kpi-label">RMSE</div><div className="kpi-value">{fmt(result.metrics.rmse)}</div><div className="kpi-unit">penalises large errors</div></div>}
                  {result.metrics.baseline_rmse !== undefined && <div className="kpi"><div className="kpi-label">Baseline RMSE</div><div className="kpi-value">{fmt(result.metrics.baseline_rmse)}</div><div className="kpi-unit">mean-only predictor</div></div>}
                  {result.metrics.improvement_vs_baseline_pct !== undefined && <div className="kpi"><div className="kpi-label">vs baseline</div><div className="kpi-value">{fmt(result.metrics.improvement_vs_baseline_pct, 1)}%</div><div className="kpi-unit">RMSE improvement</div></div>}
                  {result.metrics.mape_pct !== undefined && result.metrics.mape_pct !== null && <div className="kpi"><div className="kpi-label">MAPE</div><div className="kpi-value">{fmt(result.metrics.mape_pct, 1)}%</div><div className="kpi-unit">mean absolute % error</div></div>}
                </div>
                {result.diagnostics?.residual_plot && (
                  <>
                    <h4>Prediction errors</h4>
                    <ScatterChart x={result.diagnostics.residual_plot.predicted} y={result.diagnostics.residual_plot.residual} xTitle="Predicted" yTitle="Residual (actual − predicted)" />
                  </>
                )}
              </div>
            )}

            {result.task === "classification" && (
              <div className="stack">
                <div className="kpi-grid">
                  <div className="kpi"><div className="kpi-label">Accuracy</div><div className="kpi-value">{pct(result.metrics.accuracy)}</div><div className="kpi-unit">held-out</div></div>
                  <div className="kpi"><div className="kpi-label">Balanced accuracy</div><div className="kpi-value">{pct(result.metrics.balanced_accuracy)}</div><div className="kpi-unit">class-imbalance aware</div></div>
                  <div className="kpi"><div className="kpi-label">Macro F1</div><div className="kpi-value">{fmt(result.metrics.f1_macro, 3)}</div><div className="kpi-unit">harmonic mean</div></div>
                  <div className="kpi"><div className="kpi-label">Majority baseline</div><div className="kpi-value">{pct(result.metrics.baseline_accuracy)}</div><div className="kpi-unit">predict the most frequent class</div></div>
                  {result.metrics.roc_auc !== undefined && result.metrics.roc_auc !== null && <div className="kpi"><div className="kpi-label">ROC AUC</div><div className="kpi-value">{fmt(result.metrics.roc_auc, 3)}</div><div className="kpi-unit">ranking quality</div></div>}
                </div>
                {result.diagnostics?.confusion_matrix && (
                  <div>
                    <h4>Confusion matrix</h4>
                    <DataTable
                      columns={[
                        { key: "actual", label: "Actual \\ Predicted" },
                        ...result.diagnostics.confusion_matrix.labels.map((label: string, i: number) => ({
                          key: `c${i}`,
                          label,
                          num: true,
                          render: (row: any) => row.values[i],
                        })),
                      ]}
                      rows={result.diagnostics.confusion_matrix.labels.map((label: string, i: number) => ({
                        actual: label,
                        values: result.diagnostics.confusion_matrix.matrix[i],
                      }))}
                    />
                  </div>
                )}
                {result.diagnostics?.class_balance && (
                  <p className="small muted">
                    Class balance: {Object.entries(result.diagnostics.class_balance).map(([k, v]: [string, any]) => `${k} ${pct(v)}`).join(" · ")}
                  </p>
                )}
              </div>
            )}

            {result.task === "clustering" && (
              <div className="stack">
                <div className="kpi-grid">
                  <div className="kpi"><div className="kpi-label">Clusters</div><div className="kpi-value">{result.metrics?.clusters}</div><div className="kpi-unit">groups found</div></div>
                  <div className="kpi"><div className="kpi-label">Silhouette</div><div className="kpi-value">{fmt(result.metrics?.silhouette, 3)}</div><div className="kpi-unit">separation (−1 to 1)</div></div>
                  <div className="kpi"><div className="kpi-label">Davies-Bouldin</div><div className="kpi-value">{fmt(result.metrics?.davies_bouldin, 3)}</div><div className="kpi-unit">lower is better</div></div>
                  <div className="kpi"><div className="kpi-label">Noise points</div><div className="kpi-value">{result.metrics?.noise_points}</div><div className="kpi-unit">unassigned (DBSCAN)</div></div>
                </div>
                {result.scatter?.length > 0 && <GroupedScatter points={result.scatter} />}
                <DataTable
                  columns={[
                    { key: "cluster", label: "Cluster", num: true },
                    ...((result.cluster_profiles?.[0] ? Object.keys(result.cluster_profiles[0]).filter((k) => k !== "cluster") : []) as string[]).map((col) => ({
                      key: col,
                      label: col,
                      num: true,
                    })),
                  ]}
                  rows={(result.cluster_profiles ?? []).map((row: any) => ({
                    ...row,
                    ...Object.fromEntries(Object.entries(row).filter(([k]) => k !== "cluster").map(([k, v]: [string, any]) => [`${k}`, Array.isArray(v) ? v.join("/") : v])),
                  }))}
                />
              </div>
            )}

            {result.task === "anomaly" && (
              <div className="stack">
                <div className="kpi-grid">
                  <div className="kpi"><div className="kpi-label">Flagged records</div><div className="kpi-value">{result.anomaly_count}</div><div className="kpi-unit">of {result.n?.toLocaleString()}</div></div>
                  <div className="kpi"><div className="kpi-label">Share</div><div className="kpi-value">{pct(result.anomaly_share)}</div><div className="kpi-unit">at 5% contamination assumption</div></div>
                </div>
                <DataTable
                  maxHeight={380}
                  columns={[
                    { key: "row_index", label: "Row", num: true },
                    { key: "score", label: "Anomaly score", num: true },
                    { key: "drivers", label: "Strongest drivers", render: (r) => (r.drivers ?? []).map((d: any) => `${d.column}=${fmt(d.value)} (z ${fmt(d.robust_z, 1)})`).join(" · ") },
                  ]}
                  rows={result.anomalies ?? []}
                />
              </div>
            )}

            {result.task === "forecast" && (
              <div className="stack">
                <div className="kpi-grid">
                  <div className="kpi"><div className="kpi-label">Method</div><div className="kpi-value" style={{ fontSize: 16 }}>{result.method_label}</div><div className="kpi-unit">{result.frequency} · {result.aggregation}</div></div>
                  <div className="kpi"><div className="kpi-label">Hold-out RMSE</div><div className="kpi-value">{fmt(result.metrics?.rmse)}</div><div className="kpi-unit">{result.metrics?.holdout_periods} periods</div></div>
                  <div className="kpi"><div className="kpi-label">MAPE</div><div className="kpi-value">{result.metrics?.mape_pct !== null ? `${fmt(result.metrics?.mape_pct, 1)}%` : "—"}</div><div className="kpi-unit">hold-out</div></div>
                  <div className="kpi"><div className="kpi-label">Beats naive?</div><div className="kpi-value" style={{ fontSize: 18 }}>{result.metrics?.beats_naive_baseline ? "Yes" : "No"}</div><div className="kpi-unit">vs last-value baseline</div></div>
                </div>
                {result.history && result.forecast && (
                  <LineChart
                    x={[...result.history.map((h: any) => h.date.slice(0, 10)), ...result.forecast.map((f: any) => f.date.slice(0, 10))]}
                    series={[
                      { name: "Observed", values: [...result.history.map((h: any) => h.value), ...result.forecast.map(() => null)] },
                      { name: "Forecast", values: [...result.history.map(() => null), ...result.forecast.map((f: any) => f.forecast)], color: "#b8862f" },
                      { name: "Upper band", values: [...result.history.map(() => null), ...result.forecast.map((f: any) => f.upper)], color: "#c9b98d", dash: "dot" },
                      { name: "Lower band", values: [...result.history.map(() => null), ...result.forecast.map((f: any) => f.lower)], color: "#c9b98d", dash: "dot" },
                    ]}
                    yTitle={result.value_column}
                  />
                )}
                <DataTable
                  columns={[
                    { key: "method", label: "Method" },
                    { key: "rmse", label: "Hold-out RMSE", num: true },
                    { key: "mae", label: "MAE", num: true },
                    { key: "mape_pct", label: "MAPE %", num: true },
                  ]}
                  rows={result.comparison ?? []}
                />
              </div>
            )}

            {result.interpretation && <Callout>{result.interpretation}</Callout>}
          </Card>

          {result.feature_importance?.length > 0 && (
            <Card title="What the model relies on" subtitle="Permutation importance on the held-out set: how much error increases when a column is scrambled">
              <BarChart
                labels={result.feature_importance.map((f: any) => f.feature)}
                values={result.feature_importance.map((f: any) => f.importance)}
                horizontal
                height={Math.max(180, result.feature_importance.length * 34)}
                yTitle="Feature"
                xTitle="Increase in error when scrambled"
              />
              <DataTable
                columns={[
                  { key: "feature", label: "Feature" },
                  { key: "importance", label: "Importance", num: true },
                  { key: "relative", label: "Relative", num: true, render: (r) => pct(r.relative, 0) },
                ]}
                rows={result.feature_importance}
              />
              <p className="small muted">Predictive reliance is not a causal effect; a feature can matter to the model without driving the outcome.</p>
            </Card>
          )}

          {result.cross_validation && !result.cross_validation.error && (
            <Card title="Cross-validation stability" subtitle={`${result.cross_validation.scheme} · ${result.cross_validation.folds} folds`}>
              <div className="kpi-grid">
                <div className="kpi"><div className="kpi-label">Mean {result.cross_validation.metric}</div><div className="kpi-value">{fmt(result.cross_validation.mean, 3)}</div><div className="kpi-unit">across folds</div></div>
                <div className="kpi"><div className="kpi-label">Std deviation</div><div className="kpi-value">{fmt(result.cross_validation.std, 3)}</div><div className="kpi-unit">fold-to-fold spread</div></div>
                <div className="kpi"><div className="kpi-label">Folds</div><div className="kpi-value">{result.cross_validation.scores?.map((s: number) => s.toFixed(2)).join(" / ")}</div><div className="kpi-unit">individual scores</div></div>
              </div>
              <p className="small muted">A large spread means the single hold-out score should be treated cautiously.</p>
            </Card>
          )}

          {result.partial_dependence?.length > 0 && (
            <Card title="Partial dependence" subtitle="Average prediction as one feature varies, holding others fixed">
              <DataTable
                columns={[
                  { key: "feature", label: "Feature" },
                  { key: "points", label: "Curve", render: (r) => r.points.map((p: any) => `${fmt(p.value)} → ${fmt(p.prediction)}`).join(" · ") },
                  { key: "response", label: "Response" },
                ]}
                rows={result.partial_dependence}
              />
            </Card>
          )}

          {(result.task === "regression" || result.task === "classification") && result.__runId && (
            <Card title="Score new records" subtitle="Paste a JSON array whose keys match the model features">
              <textarea
                rows={6}
                value={predictText}
                onChange={(e) => setPredictText(e.target.value)}
                placeholder={JSON.stringify([Object.fromEntries((result.features ?? []).map((f: string) => [f, 0]))], null, 2)}
                style={{ fontFamily: "var(--mono)", fontSize: 12 }}
              />
              <div className="row" style={{ marginTop: 10 }}>
                <button className="btn btn-primary btn-sm" onClick={predict} disabled={!predictText.trim()}>Predict</button>
                {predictError && <span className="small" style={{ color: "var(--danger)" }}>{predictError}</span>}
              </div>
              {predictions && (
                <div className="raw-json" style={{ marginTop: 10 }}>{JSON.stringify(predictions.predictions, null, 2)}</div>
              )}
            </Card>
          )}

          <Caveats items={result.limitations} />
        </>
      )}

      {!result && !busy && <Empty title="No experiment loaded"><p className="muted">Configure a task above, or open a previous run below.</p></Empty>}

      <Card title="Model history" subtitle="Every run is persisted with its metrics and diagnostics">
        <StateBlock loading={runs.loading} error={runs.error}>
          {runs.data?.models?.length ? (
            <DataTable
              columns={[
                { key: "task", label: "Task" },
                { key: "algorithm", label: "Algorithm" },
                { key: "table", label: "Table" },
                { key: "target", label: "Target", render: (r) => r.target ?? "—" },
                { key: "metrics", label: "Headline metric", render: (r) => (r.task === "regression" ? `R² ${fmt(r.metrics.r2, 3)}` : r.task === "classification" ? `acc ${pct(r.metrics.accuracy)}` : Object.keys(r.metrics).slice(0, 2).map((k) => `${k} ${fmt(r.metrics[k], 2)}`).join(", ")) },
                { key: "created_at", label: "When", render: (r) => new Date(r.created_at).toLocaleString() },
                {
                  key: "open",
                  label: "",
                  render: (r) => (
                    <div className="row">
                      <button className="btn btn-sm" onClick={() => loadRun(r)}>Open</button>
                      <button
                        className="btn btn-sm btn-danger"
                        onClick={async () => {
                          if (!confirm("Delete this model run?")) return;
                          await api.deleteModel(dataset.id, r.id);
                          setRunsVersion((v) => v + 1);
                        }}
                      >
                        Delete
                      </button>
                    </div>
                  ),
                },
              ]}
              rows={runs.data.models}
            />
          ) : (
            <p className="muted">No models trained yet.</p>
          )}
        </StateBlock>
      </Card>
    </div>
  );
}
