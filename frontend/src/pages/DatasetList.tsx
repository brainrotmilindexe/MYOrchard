import { useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api";
import { Badge, Card, Empty, ErrorBox, Loading, QualityBadge, fmt, useAsync } from "../components/ui";

export default function DatasetList() {
  const navigate = useNavigate();
  const [version, setVersion] = useState(0);
  const { loading, data, error } = useAsync(() => api.listDatasets(), [version]);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [showUpload, setShowUpload] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  async function handleFiles(fileList: FileList | null) {
    if (!fileList?.length) return;
    setUploading(true);
    setUploadError(null);
    try {
      const files = Array.from(fileList);
      const dataset = await api.upload(files, files[0].name.replace(/\.[^.]+$/, ""), "");
      navigate(`/datasets/${dataset.id}/overview`);
    } catch (err: any) {
      setUploadError(err.message ?? "Upload failed");
    } finally {
      setUploading(false);
    }
  }

  async function remove(id: string, name: string) {
    if (!confirm(`Delete "${name}" permanently? The uploaded data and its analyses will be removed from this server.`)) return;
    await api.deleteDataset(id);
    setVersion((v) => v + 1);
  }

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="wordmark">
          <span className="dot" /> MYOrchard
        </div>
        <div>
          <div className="side-label">Workspace</div>
          <nav className="side-nav">
            <Link to="/datasets" className="active">
              <span>Datasets</span>
            </Link>
          </nav>
        </div>
        <div className="side-foot">
          <span>Local workspace · data never leaves this server</span>
          <Link to="/">Landing page</Link>
        </div>
      </aside>

      <main className="main">
        <div className="topbar">
          <div>
            <div className="crumb">Workspace</div>
            <h1>Your datasets</h1>
          </div>
          <div className="row">
            <button className="btn btn-accent" onClick={() => setShowUpload((s) => !s)}>
              + Upload data
            </button>
          </div>
        </div>

        <div className="content stack">
          {showUpload && (
            <Card title="Upload data" subtitle="CSV, Excel, JSON or Parquet · multiple files become related tables">
              <div className="stack-sm">
                <input
                  ref={inputRef}
                  type="file"
                  accept=".csv,.xlsx,.xls,.xlsm,.json,.parquet"
                  multiple
                  onChange={(e) => handleFiles(e.target.files)}
                  disabled={uploading}
                />
                {uploading && <Loading label="Reading, profiling and storing your data…" />}
                {uploadError && <ErrorBox message={uploadError} />}
                <p className="small muted" style={{ margin: 0 }}>
                  Files are validated, stored privately for this workspace and profiled immediately.
                </p>
              </div>
            </Card>
          )}

          {loading && <Loading label="Loading datasets…" />}
          {error && <ErrorBox message={error} />}
          {data && data.datasets.length === 0 && (
            <Empty title="No datasets yet">
              <p className="muted">Upload a file or load the synthetic demonstration dataset to begin.</p>
              <button
                className="btn btn-primary"
                onClick={async () => {
                  const dataset = await api.installDemo();
                  navigate(`/datasets/${dataset.id}/overview`);
                }}
              >
                Load demonstration dataset
              </button>
            </Empty>
          )}

          <div className="ds-grid">
            {data?.datasets.map((dataset) => (
              <Card key={dataset.id} className="ds-card">
                <div className="row-between">
                  <Link className="ds-title" to={`/datasets/${dataset.id}/overview`}>
                    {dataset.name}
                  </Link>
                  {dataset.source === "demo" ? <Badge tone="gold">synthetic demo</Badge> : <Badge>upload</Badge>}
                </div>
                <div className="ds-meta">
                  <span>{dataset.tables} tables</span>
                  <span>{fmt(dataset.rows, 0)} rows</span>
                  <span>{dataset.columns} columns</span>
                  <span>{dataset.domain}</span>
                </div>
                <div className="row-between" style={{ marginTop: "auto" }}>
                  <QualityBadge score={dataset.quality_score} />
                  <div className="row">
                    <Link className="btn btn-sm" to={`/datasets/${dataset.id}/overview`}>
                      Open
                    </Link>
                    <button className="btn btn-sm btn-danger" onClick={() => remove(dataset.id, dataset.name)}>
                      Delete
                    </button>
                  </div>
                </div>
                <div className="small muted">
                  Created {new Date(dataset.created_at).toLocaleString()} · updated{" "}
                  {new Date(dataset.updated_at).toLocaleString()}
                </div>
              </Card>
            ))}
          </div>
        </div>
      </main>
    </div>
  );
}
