import { useState } from "react";
import { Link, NavLink, useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import { ErrorBox, QualityBadge, useAsync } from "../components/ui";
import Overview from "./tabs/Overview";
import DataTab from "./tabs/Data";
import Quality from "./tabs/Quality";
import Explore from "./tabs/Explore";
import Statistics from "./tabs/Statistics";
import Agriculture from "./tabs/Agriculture";
import Business from "./tabs/Business";
import Insights from "./tabs/Insights";
import Models from "./tabs/Models";
import Simulate from "./tabs/Simulate";
import Reports from "./tabs/Reports";

const GROUPS: { group: string; items: { key: string; label: string; index: string }[] }[] = [
  {
    group: "Workspace",
    items: [
      { key: "overview", label: "Overview", index: "01" },
      { key: "insights", label: "Discoveries", index: "08" },
      { key: "reports", label: "Reports", index: "11" },
    ],
  },
  {
    group: "Data",
    items: [
      { key: "data", label: "Data & cleaning", index: "02" },
      { key: "quality", label: "Data quality", index: "03" },
    ],
  },
  {
    group: "Analyse",
    items: [
      { key: "explore", label: "Explore", index: "04" },
      { key: "statistics", label: "Statistics", index: "05" },
    ],
  },
  {
    group: "Domains",
    items: [
      { key: "agriculture", label: "Agriculture", index: "06" },
      { key: "business", label: "Business", index: "07" },
    ],
  },
  {
    group: "Decide",
    items: [
      { key: "models", label: "Models", index: "09" },
      { key: "simulate", label: "Simulate", index: "10" },
    ],
  },
];

const TITLES: Record<string, { title: string; lead: string }> = {
  overview: { title: "Dataset overview", lead: "What this dataset contains, how usable it is, and where to start." },
  data: { title: "Data & cleaning", lead: "Inspect records, correct column meanings and apply documented transformations." },
  quality: { title: "Data quality", lead: "A transparent score with its components, inputs and every flagged issue." },
  explore: { title: "Exploratory analysis", lead: "Distributions, relationships, groups and time — chosen from the variable types present." },
  statistics: { title: "Statistical analysis", lead: "Hypothesis tests and regression with assumption checks, effect sizes and limitations." },
  agriculture: { title: "Agricultural intelligence", lead: "Production, yield, quality and field performance — only where the fields support it." },
  business: { title: "Commercial intelligence", lead: "Revenue, products, customers and concentration, computed from the data present." },
  insights: { title: "Discoveries", lead: "Automatically generated analytical questions, ranked by potential importance." },
  models: { title: "Predictive modelling", lead: "Guarded train/test workflows, honest metrics and interpretable results." },
  simulate: { title: "Scenario simulation", lead: "Change assumptions and see the arithmetic — hypothetical, never presented as fact." },
  reports: { title: "Reports", lead: "Export the calculated results, methods and limitations." },
};

export default function Workspace() {
  const { datasetId, tab } = useParams();
  const navigate = useNavigate();
  const [version, setVersion] = useState(0);
  const { loading, data, error } = useAsync(() => api.getDataset(datasetId!), [datasetId, version]);

  const [table, setTable] = useState<string>("");
  const dataset = data;
  const effectiveTable =
    table && dataset?.table_details?.some((t: any) => t.name === table)
      ? table
      : [...(dataset?.table_details ?? [])].sort((a: any, b: any) => b.n_rows - a.n_rows)[0]?.name ?? "";

  if (loading) {
    return (
      <div className="boot">
        <span className="spinner" />
        <p className="muted">Loading dataset…</p>
      </div>
    );
  }
  if (error) {
    return (
      <div className="content">
        <ErrorBox message={error} />
        <p style={{ marginTop: 14 }}>
          <Link to="/datasets">← Back to datasets</Link>
        </p>
      </div>
    );
  }
  if (!dataset) return null;

  const reload = () => setVersion((v) => v + 1);
  const props = { dataset, reload, table: effectiveTable, setTable };
  const meta = TITLES[tab ?? "overview"] ?? TITLES.overview;

  return (
    <div className="shell">
      <aside className="sidebar">
        <Link to="/datasets" style={{ textDecoration: "none" }}>
          <div className="wordmark">
            <span className="dot" /> MYOrchard
          </div>
        </Link>
        <div className="card tight" style={{ background: "rgba(255,255,255,0.06)", borderColor: "rgba(255,255,255,0.12)", boxShadow: "none" }}>
          <div style={{ fontSize: 13, color: "#f3f1e6", fontFamily: "var(--serif)", lineHeight: 1.3 }}>{dataset.name}</div>
          <div className="row" style={{ marginTop: 8, gap: 6 }}>
            <span className="badge" style={{ background: "rgba(255,255,255,0.1)", borderColor: "rgba(255,255,255,0.16)", color: "#dfe8e1" }}>
              {dataset.tables} tables
            </span>
            <span className="badge" style={{ background: "rgba(255,255,255,0.1)", borderColor: "rgba(255,255,255,0.16)", color: "#dfe8e1" }}>
              {dataset.rows.toLocaleString()} rows
            </span>
          </div>
        </div>
        {GROUPS.map((group) => (
          <div key={group.group}>
            <div className="side-label">{group.group}</div>
            <nav className="side-nav">
              {group.items.map((item) => (
                <NavLink key={item.key} to={`/datasets/${dataset.id}/${item.key}`} className={({ isActive }) => (isActive ? "active" : "")}>
                  <span>{item.label}</span>
                  <span className="idx">{item.index}</span>
                </NavLink>
              ))}
            </nav>
          </div>
        ))}
        <div className="side-foot">
          {dataset.source === "demo" && <span>Synthetic demonstration data.</span>}
          <Link to="/datasets">← All datasets</Link>
          <button
            className="btn btn-sm"
            style={{ marginTop: 4 }}
            onClick={() => navigate("/datasets")}
          >
            Switch dataset
          </button>
        </div>
      </aside>

      <main className="main">
        <div className="topbar">
          <div>
            <div className="crumb">{meta.title}</div>
            <h1>{dataset.name}</h1>
          </div>
          <div className="row">
            {dataset.source === "demo" && <span className="badge gold">synthetic demonstration</span>}
            <QualityBadge score={dataset.quality_score} />
          </div>
        </div>
        <div className="content stack">
          <p className="lead" style={{ margin: 0 }}>
            {meta.lead}
          </p>

          {tab === "overview" && <Overview {...props} />}
          {tab === "data" && <DataTab {...props} />}
          {tab === "quality" && <Quality {...props} />}
          {tab === "explore" && <Explore {...props} />}
          {tab === "statistics" && <Statistics {...props} />}
          {tab === "agriculture" && <Agriculture {...props} />}
          {tab === "business" && <Business {...props} />}
          {tab === "insights" && <Insights {...props} />}
          {tab === "models" && <Models {...props} />}
          {tab === "simulate" && <Simulate {...props} />}
          {tab === "reports" && <Reports {...props} />}
          {!["overview", "data", "quality", "explore", "statistics", "agriculture", "business", "insights", "models", "simulate", "reports"].includes(tab ?? "") && (
            <ErrorBox message={`Unknown section '${tab}'`} />
          )}
        </div>
      </main>
    </div>
  );
}
