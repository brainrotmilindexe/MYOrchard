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
          <span>Universal analytics workspace</span>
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
            Executive PDF, multi-sheet Excel and CSV exports containing the calculated results, methods and
            limitations.
          </p>
        </div>
      </div>
    </div>
  );
}
