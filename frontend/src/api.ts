const KEY = "myorchard.workspace-key";

export function getWorkspaceKey(): string {
  let key = localStorage.getItem(KEY);
  if (!key || !/^[A-Za-z0-9\-_]{16,128}$/.test(key)) {
    key = `ws-${crypto.randomUUID()}-${crypto.randomUUID()}`;
    localStorage.setItem(KEY, key);
  }
  return key;
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("X-Workspace-Key", getWorkspaceKey());
  if (init.body && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(path, { ...init, headers });
  if (!response.ok) {
    let message = `${response.status} ${response.statusText}`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (Array.isArray(body.detail)) message = body.detail.map((d: any) => d.msg).join("; ");
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(message, response.status);
  }
  return (await response.json()) as T;
}

export type AnyRecord = Record<string, any>;

export const api = {
  health: () => request<AnyRecord>("/api/health"),
  listDatasets: () => request<{ datasets: AnyRecord[] }>("/api/datasets"),
  getDataset: (id: string) => request<AnyRecord>(`/api/datasets/${id}`),
  installDemo: () => request<AnyRecord>("/api/datasets/demo", { method: "POST" }),
  rename: (id: string, name: string, description?: string) =>
    request<AnyRecord>(`/api/datasets/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ name, description }),
    }),
  deleteDataset: (id: string) =>
    request<AnyRecord>(`/api/datasets/${id}`, { method: "DELETE" }),
  upload: (files: File[], name: string, description: string) => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    form.append("name", name);
    form.append("description", description);
    return request<AnyRecord>("/api/datasets", { method: "POST", body: form });
  },
  rows: (
    id: string,
    table: string,
    params: { limit?: number; offset?: number; sort?: string; order?: string; search?: string } = {}
  ) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") query.set(k, String(v));
    });
    return request<AnyRecord>(`/api/datasets/${id}/tables/${encodeURIComponent(table)}/rows?${query}`);
  },
  quality: (id: string) => request<AnyRecord>(`/api/datasets/${id}/quality`),
  lineage: (id: string) => request<AnyRecord>(`/api/datasets/${id}/lineage`),
  mappings: (id: string, mappings: AnyRecord[]) =>
    request<AnyRecord>(`/api/datasets/${id}/mappings`, {
      method: "PUT",
      body: JSON.stringify({ mappings }),
    }),
  clean: (id: string, payload: AnyRecord) =>
    request<AnyRecord>(`/api/datasets/${id}/clean`, { method: "POST", body: JSON.stringify(payload) }),
  edaOverview: (id: string, table: string) =>
    request<AnyRecord>(`/api/datasets/${id}/tables/${encodeURIComponent(table)}/eda/overview`),
  univariate: (id: string, table: string, column: string) =>
    request<AnyRecord>(
      `/api/datasets/${id}/tables/${encodeURIComponent(table)}/eda/univariate?column=${encodeURIComponent(column)}`
    ),
  correlation: (id: string, table: string, columns?: string[], method = "pearson") => {
    const query = new URLSearchParams({ method });
    if (columns?.length) query.set("columns", columns.join(","));
    return request<AnyRecord>(`/api/datasets/${id}/tables/${encodeURIComponent(table)}/eda/correlation?${query}`);
  },
  bivariate: (id: string, table: string, x: string, y: string) =>
    request<AnyRecord>(
      `/api/datasets/${id}/tables/${encodeURIComponent(table)}/eda/bivariate?x=${encodeURIComponent(x)}&y=${encodeURIComponent(y)}`
    ),
  temporal: (id: string, table: string, dateColumn: string, measure: string, freq = "ME", agg = "sum") => {
    const query = new URLSearchParams({ date_column: dateColumn, measure, freq, agg });
    return request<AnyRecord>(`/api/datasets/${id}/tables/${encodeURIComponent(table)}/eda/temporal?${query}`);
  },
  groups: (id: string, table: string, measure: string, group: string) => {
    const query = new URLSearchParams({ measure, group });
    return request<AnyRecord>(`/api/datasets/${id}/tables/${encodeURIComponent(table)}/eda/groups?${query}`);
  },
  pca: (id: string, table: string) =>
    request<AnyRecord>(`/api/datasets/${id}/tables/${encodeURIComponent(table)}/eda/pca`),
  statsTest: (id: string, payload: AnyRecord) =>
    request<AnyRecord>(`/api/datasets/${id}/stats/test`, { method: "POST", body: JSON.stringify(payload) }),
  regression: (id: string, payload: AnyRecord) =>
    request<AnyRecord>(`/api/datasets/${id}/stats/regression`, { method: "POST", body: JSON.stringify(payload) }),
  agriculture: (id: string, table?: string) =>
    request<AnyRecord>(`/api/datasets/${id}/agriculture${table ? `?table=${encodeURIComponent(table)}` : ""}`),
  business: (id: string, table?: string) =>
    request<AnyRecord>(`/api/datasets/${id}/business${table ? `?table=${encodeURIComponent(table)}` : ""}`),
  insights: (id: string) => request<AnyRecord>(`/api/datasets/${id}/insights`),
  simulate: (id: string, payload: AnyRecord) =>
    request<AnyRecord>(`/api/datasets/${id}/simulate`, { method: "POST", body: JSON.stringify(payload) }),
  train: (id: string, payload: AnyRecord) =>
    request<AnyRecord>(`/api/datasets/${id}/models`, { method: "POST", body: JSON.stringify(payload) }),
  models: (id: string) => request<AnyRecord>(`/api/datasets/${id}/models`),
  predict: (id: string, runId: string, records: AnyRecord[]) =>
    request<AnyRecord>(`/api/datasets/${id}/models/${runId}/predict`, {
      method: "POST",
      body: JSON.stringify({ model_run_id: runId, records }),
    }),
  deleteModel: (id: string, runId: string) =>
    request<AnyRecord>(`/api/datasets/${id}/models/${runId}`, { method: "DELETE" }),
  mlSuggestions: (id: string, table: string) =>
    request<AnyRecord>(`/api/datasets/${id}/tables/${encodeURIComponent(table)}/ml-suggestions`),
  reports: (id: string) => request<AnyRecord>(`/api/datasets/${id}/reports`),
};

async function download(path: string, filename?: string) {
  const response = await fetch(path, { headers: { "X-Workspace-Key": getWorkspaceKey() } });
  if (!response.ok) {
    let detail = `${response.status}`;
    try {
      const body = await response.json();
      detail = body.detail ?? detail;
    } catch {
      /* ignore */
    }
    throw new ApiError(detail, response.status);
  }
  const blob = await response.blob();
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const match = /filename="?([^"]+)"?/.exec(disposition);
  const name = filename ?? match?.[1] ?? "myorchard-download";
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = name;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export const downloads = {
  report: (id: string, kind: string, fmt: "pdf" | "xlsx" | "csv" | "html") =>
    download(`/api/datasets/${id}/reports/${kind}?fmt=${fmt}`),
  table: (id: string, table: string, fmt: "csv" | "xlsx") =>
    download(`/api/datasets/${id}/tables/${encodeURIComponent(table)}/export?fmt=${fmt}`),
};
