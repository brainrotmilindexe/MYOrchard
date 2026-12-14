import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";

export default function Landing({ unavailable = false }: { unavailable?: boolean }) {
  const navigate = useNavigate();
  const inputRef = useRef<HTMLInputElement>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState<"demo" | "upload" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [drag, setDrag] = useState(false);

  async function loadDemo() {
    setBusy("demo");
    setError(null);
    try {
      const dataset = await api.installDemo();
      navigate(`/datasets/${dataset.id}/overview`);
    } catch (err: any) {
      setError(err.message ?? "Could not load the demonstration dataset");
      setBusy(null);
    }
  }

  async function upload() {
    if (!files.length) return;
    setBusy("upload");
    setError(null);
    try {
      const dataset = await api.upload(files, name || files[0].name.replace(/\.[^.]+$/, ""), "");
      navigate(`/datasets/${dataset.id}/overview`);
    } catch (err: any) {
      setError(err.message ?? "Upload failed");
      setBusy(null);
    }
  }

  return (
    <div className="landing">
      <div className="landing-top">
        <div className="wordmark">
          <span className="dot" /> MYOrchard
        </div>
        <div className="row small muted">
          <a className="top-link" href="#why">Why MYOrchard?</a>
          <a className="top-link" href="#use-cases">Use cases</a>
          <a className="top-link" href="#methodology">Methodology</a>
          <a className="btn btn-sm" href="/api/health" target="_blank" rel="noreferrer">
            API status
          </a>
        </div>
      </div>

      <div className="hero">
        <div>
          <div className="flow" style={{ marginBottom: 14 }}>
            <span>Upload</span><span className="sep">→</span>
            <span>Profile</span><span className="sep">→</span>
            <span>Clean</span><span className="sep">→</span>
            <span>Analyse</span><span className="sep">→</span>
            <span>Model</span><span className="sep">→</span>
            <span>Report</span>
          </div>
          <h1>From a spreadsheet to a defensible analysis.</h1>
          <p className="lede">
            MYOrchard is an agricultural and commercial analytics platform. Upload your own data and it
            profiles every column, scores data quality, runs exploratory and statistical analysis, models
            outcomes with honest validation, and reports the result — without a line of code.
          </p>
          <p className="lede" style={{ marginTop: 10 }}>
            Built for orchards, farms and agribusiness, but the engine works on any structured dataset:
            sales, customers, costs, production records.
          </p>
          <div className="hero-actions">
            <button className="btn btn-primary" onClick={loadDemo} disabled={busy !== null}>
              {busy === "demo" ? <span className="spinner" /> : null} Explore the demonstration dataset
            </button>
            <button className="btn" onClick={() => inputRef.current?.click()} disabled={busy !== null}>
              Upload a file
            </button>
          </div>
          <p className="small muted" style={{ marginTop: 12 }}>
            Demonstration data is the original MYOrchard mango dataset: 15 synthetic seasons, 7 related tables.
            It is synthetic and must never be read as real agricultural results.
          </p>
          {unavailable && (
            <div className="error" style={{ marginTop: 12 }}>
              The API is not responding. Start the backend with <code>uvicorn backend.app.main:app</code> and reload.
            </div>
          )}
        </div>

        <div className="upload-panel">
          <div className="row-between" style={{ marginBottom: 12 }}>
            <strong>Start with your own data</strong>
            <span className="small muted">CSV · XLSX · XLS</span>
          </div>
          <div
            className={`dropzone${drag ? " drag" : ""}`}
            onClick={() => inputRef.current?.click()}
            onDragOver={(e) => {
              e.preventDefault();
              setDrag(true);
            }}
            onDragLeave={() => setDrag(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDrag(false);
              const dropped = Array.from(e.dataTransfer.files);
              setFiles(dropped);
              if (!name && dropped.length) setName(dropped[0].name.replace(/\.[^.]+$/, ""));
            }}
          >
            <div style={{ fontSize: 26, color: "var(--accent)", marginBottom: 6 }}>⇪</div>
            <strong>Drop files here or click to browse</strong>
            <p className="small muted" style={{ margin: "6px 0 0" }}>
              Multiple files are treated as related tables. Nothing leaves this server.
            </p>
          </div>
          <input
            ref={inputRef}
            type="file"
            accept=".csv,.xlsx,.xls,.xlsm,.json,.parquet"
            multiple
            style={{ display: "none" }}
            onChange={(e) => {
              const chosen = Array.from(e.target.files ?? []);
              setFiles(chosen);
              if (!name && chosen.length) setName(chosen[0].name.replace(/\.[^.]+$/, ""));
            }}
          />
          {files.length > 0 && (
            <div className="stack-sm" style={{ marginTop: 14 }}>
              <div className="pill-list">
                {files.map((f) => (
                  <span className="badge" key={f.name}>
                    {f.name} · {(f.size / 1024).toFixed(0)} KB
                  </span>
                ))}
              </div>
              <label className="field">
                <span>Dataset name</span>
                <input type="text" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Orchard 2026 harvest" />
              </label>
              <button className="btn btn-primary" onClick={upload} disabled={busy !== null}>
                {busy === "upload" ? <span className="spinner" /> : null} Upload and profile
              </button>
            </div>
          )}
          {error && <div className="error" style={{ marginTop: 12 }}>{error}</div>}
          <p className="small muted" style={{ marginTop: 14, marginBottom: 0 }}>
            CSV, Excel, JSON or Parquet. Limit: 100 MB per file, 2,000,000 rows per table, up to 10 files at once.
          </p>
        </div>
      </div>

      <div className="feature-grid">
        <div className="feature">
          <h4>Profiling &amp; quality</h4>
          <p className="small muted">
            Type inference, semantic roles, missingness, duplicates, consistency and a transparent quality
            score with its formula exposed.
          </p>
        </div>
        <div className="feature">
          <h4>Statistics done honestly</h4>
          <p className="small muted">
            Assumption checks, effect sizes, confidence intervals and plain-language interpretation for every
            test. Correlation is never called causation.
          </p>
        </div>
        <div className="feature">
          <h4>Agriculture &amp; business</h4>
          <p className="small muted">
            Yield per acre, wastage, block performance, revenue, margin and customer concentration — computed
            only when the required fields exist.
          </p>
        </div>
        <div className="feature">
          <h4>Machine learning with guardrails</h4>
          <p className="small muted">
            Hold-out and time-aware validation, baseline comparison, cross-validation, permutation importance and
            leakage checks.
          </p>
        </div>
        <div className="feature">
          <h4>Scenario simulation</h4>
          <p className="small muted">
            Change price, volume, cost or wastage and see the arithmetic, sensitivity and tornado view — clearly
            labelled as hypothetical.
          </p>
        </div>
        <div className="feature">
          <h4>Reports you can hand over</h4>
          <p className="small muted">
            Executive PDF, standalone HTML, multi-sheet Excel, CSV and JSON exports containing the calculated
            results, methods and limitations.
          </p>
        </div>
      </div>

      <section className="landing-section" id="why">
        <span className="eyebrow">Why MYOrchard?</span>
        <h2>
          Analysis is not just about getting an answer. It is about understanding, verifying and reproducing how
          that answer was obtained.
        </h2>
        <p className="lede">
          A real question usually crosses several tools: a spreadsheet, a cleaning script, a statistics package,
          a notebook, a chart tool and a document. Each tool works. The joins between them are where the record
          is lost — which rows were dropped, which test was used, which model version produced the number.
          MYOrchard keeps those steps in one workspace, on one dataset, so the result can be checked later.
        </p>

        <div className="why-grid">
          <div className="why-card">
            <h4>One record, not many files</h4>
            <p className="small muted">
              The original upload stays untouched. Cleaning steps are numbered, parameterised and reversible.
              Every statistical result and model run is stored with the settings that produced it.
            </p>
          </div>
          <div className="why-card">
            <h4>Numbers come from code</h4>
            <p className="small muted">
              SciPy, statsmodels and scikit-learn compute every figure. Each test reports its assumptions,
              effect size and limitations. Nothing is invented to look complete.
            </p>
          </div>
          <div className="why-card">
            <h4>Refusal over guessing</h4>
            <p className="small muted">
              Agricultural, commercial and model modules run only when the required columns exist. When the data
              cannot support a method, the platform says so and names what is missing.
            </p>
          </div>
        </div>

        <h3 className="compare-title">How it relates to tools you already use</h3>
        <p className="small muted" style={{ maxWidth: "70ch" }}>
          MYOrchard does not claim better algorithms or a replacement for these tools. It combines a guided
          workflow with a stored record of each step.
        </p>
        <div className="table-wrap">
          <table className="compare">
            <thead>
              <tr>
                <th>Tool</th>
                <th>Strong at</th>
                <th>Where MYOrchard differs</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>Google Search</td>
                <td>Finding methods, definitions and public datasets</td>
                <td>Runs and records the analysis on your own file</td>
              </tr>
              <tr>
                <td>General AI assistants</td>
                <td>Explanation, drafting, code suggestions, critique</td>
                <td>Deterministic calculations; the steps and settings are stored</td>
              </tr>
              <tr>
                <td>Excel / Google Sheets</td>
                <td>Data entry, quick arithmetic, flexible small models</td>
                <td>Cleaning and tests are explicit, recorded operations</td>
              </tr>
              <tr>
                <td>Power BI / Tableau</td>
                <td>Interactive dashboards and monitoring</td>
                <td>Statistics, model validation and reports beside the data preparation</td>
              </tr>
              <tr>
                <td>Python / R</td>
                <td>Full analytical freedom and custom methods</td>
                <td>A guided path for people who do not write code; Python stays available</td>
              </tr>
              <tr>
                <td>Specialised statistical software</td>
                <td>Mature implementations of specific procedures</td>
                <td>Documented, tested method set, not a claim of equivalence</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section className="landing-section" id="use-cases">
        <span className="eyebrow">Use cases</span>
        <h2>Three complete workflows</h2>
        <div className="why-grid">
          <div className="why-card">
            <h4>1 · Production and profitability</h4>
            <p className="small muted">
              Load a harvest table, confirm the quantity and area roles, read yield per acre and rejection by
              variety, then test whether variety means differ (ANOVA with assumption checks and effect size).
              Export the agricultural report.
            </p>
            <a className="small-link" href="https://github.com/brainrotmilindexe/MYOrchard/blob/main/docs/USE_CASES.md" target="_blank" rel="noreferrer">
              Read the full walkthrough →
            </a>
          </div>
          <div className="why-card">
            <h4>2 · General statistical comparison</h4>
            <p className="small muted">
              Upload sales data, clean duplicates and missing values with a preview, inspect distributions and
              correlations, then compare two groups with Welch's t-test and a confidence interval for the
              difference.
            </p>
            <a className="small-link" href="https://github.com/brainrotmilindexe/MYOrchard/blob/main/docs/USE_CASES.md" target="_blank" rel="noreferrer">
              Read the full walkthrough →
            </a>
          </div>
          <div className="why-card">
            <h4>3 · Forecasting and modelling</h4>
            <p className="small muted">
              Choose a date column and a measure, compare naive, exponential smoothing, ARIMA and lag-based
              models on a held-out period, read the forecast interval and export the model evaluation report.
            </p>
            <a className="small-link" href="https://github.com/brainrotmilindexe/MYOrchard/blob/main/docs/USE_CASES.md" target="_blank" rel="noreferrer">
              Read the full walkthrough →
            </a>
          </div>
        </div>
        <p className="small muted" style={{ marginTop: 14 }}>
          The walkthroughs use the synthetic demonstration dataset where stated. No real farm or market figures
          are presented as results.
        </p>
      </section>

      <section className="landing-section" id="methodology">
        <span className="eyebrow">Methodology and trust</span>
        <h2>How a result can be checked</h2>
        <div className="trust-grid">
          <div>
            <strong>Assumptions</strong>
            <p className="small muted">Normality, variance and expected-count checks run with each test; failures are reported with an alternative.</p>
          </div>
          <div>
            <strong>Leakage control</strong>
            <p className="small muted">Chronological splits for time data, pipelines for preprocessing, target-derived columns excluded.</p>
          </div>
          <div>
            <strong>Baselines</strong>
            <p className="small muted">Every model is reported next to a naive baseline so complexity must earn its place.</p>
          </div>
          <div>
            <strong>Reproducibility</strong>
            <p className="small muted">Fixed seed, stored parameters and metrics, reports rebuilt at export time.</p>
          </div>
          <div>
            <strong>Uncertainty</strong>
            <p className="small muted">Confidence intervals, forecast intervals and explicit hypothetical labelling for scenarios.</p>
          </div>
          <div>
            <strong>Evidence</strong>
            <p className="small muted">99 automated tests, including checks against SciPy and known reference data.</p>
          </div>
        </div>
        <a className="small-link" href="https://github.com/brainrotmilindexe/MYOrchard/blob/main/docs/ANALYTICAL_TRUST.md" target="_blank" rel="noreferrer">
          Analytical trust document →
        </a>
      </section>

      <footer className="landing-footer" id="about">
        <div>
          <strong>MYOrchard</strong>
          <p className="small muted" style={{ margin: "4px 0 0" }}>
            An integrated analytics workspace for agricultural and commercial data. Built with FastAPI, React,
            pandas, SciPy, statsmodels and scikit-learn. Demonstration data is synthetic.
          </p>
        </div>
        <div className="row small">
          <a href="https://github.com/brainrotmilindexe/MYOrchard" target="_blank" rel="noreferrer">Repository</a>
          <a href="https://github.com/brainrotmilindexe/MYOrchard/blob/main/docs/USER_GUIDE.md" target="_blank" rel="noreferrer">User guide</a>
          <a href="https://github.com/brainrotmilindexe/MYOrchard/blob/main/docs/METHODOLOGY.md" target="_blank" rel="noreferrer">Methodology</a>
          <a href="/docs" target="_blank" rel="noreferrer">API</a>
        </div>
      </footer>
    </div>
  );
}
