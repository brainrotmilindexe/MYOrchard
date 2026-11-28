import { useEffect, useState } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { api } from "./api";
import Landing from "./pages/Landing";
import DatasetList from "./pages/DatasetList";
import Workspace from "./pages/Workspace";

function Home() {
  const [state, setState] = useState<"loading" | "empty" | "ready" | "error">("loading");

  useEffect(() => {
    api
      .listDatasets()
      .then((res) => setState(res.datasets.length ? "ready" : "empty"))
      .catch(() => setState("error"));
  }, []);

  if (state === "loading") {
    return (
      <div className="boot">
        <div className="boot-mark">MYOrchard</div>
        <p className="muted">Opening your workspace…</p>
      </div>
    );
  }
  if (state === "ready") return <Navigate to="/datasets" replace />;
  return <Landing unavailable={state === "error"} />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Home />} />
      <Route path="/datasets" element={<DatasetList />} />
      <Route path="/datasets/:datasetId" element={<Navigate to="overview" replace />} />
      <Route path="/datasets/:datasetId/:tab" element={<Workspace />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
