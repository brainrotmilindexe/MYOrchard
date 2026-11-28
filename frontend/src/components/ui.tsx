import { ReactNode, useEffect, useState } from "react";

export function useAsync<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [state, setState] = useState<{ loading: boolean; data: T | null; error: string | null }>({
    loading: true,
    data: null,
    error: null,
  });
  useEffect(() => {
    let alive = true;
    setState((prev) => ({ ...prev, loading: true, error: null }));
    fn()
      .then((data) => alive && setState({ loading: false, data, error: null }))
      .catch((err) => alive && setState({ loading: false, data: null, error: err?.message ?? String(err) }));
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  return state;
}

export function fmt(value: unknown, digits = 2): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "string") return value;
  if (typeof value !== "number" || Number.isNaN(value)) return "—";
  const abs = Math.abs(value);
  if (abs >= 1_000_000_000) return `${(value / 1_000_000_000).toFixed(digits)}B`;
  if (abs >= 1_000_000) return `${(value / 1_000_000).toFixed(digits)}M`;
  if (abs >= 10_000) return `${(value / 1_000).toFixed(digits)}k`;
  if (abs > 0 && abs < 0.01) return value.toExponential(2);
  return value.toLocaleString(undefined, { maximumFractionDigits: digits });
}

export function pct(value: unknown, digits = 1): string {
  if (typeof value !== "number" || Number.isNaN(value)) return "—";
  return `${(value * 100).toFixed(digits)}%`;
}

export function fmtKpi(kpi: any): string {
  if (kpi?.value === null || kpi?.value === undefined) return "—";
  if (kpi.format === "percent") return pct(kpi.value);
  return fmt(kpi.value);
}

export function Card({
  title,
  subtitle,
  actions,
  children,
  tight,
  className = "",
}: {
  title?: ReactNode;
  subtitle?: ReactNode;
  actions?: ReactNode;
  children?: ReactNode;
  tight?: boolean;
  className?: string;
}) {
  return (
    <section className={`card${tight ? " tight" : ""} ${className}`}>
      {(title || actions) && (
        <div className="card-head">
          <div>
            {title && <h3>{title}</h3>}
            {subtitle && <p className="card-sub">{subtitle}</p>}
          </div>
          {actions && <div className="row">{actions}</div>}
        </div>
      )}
      {children}
    </section>
  );
}

export function Badge({ children, tone = "" }: { children: ReactNode; tone?: string }) {
  return <span className={`badge ${tone}`}>{children}</span>;
}

export function QualityBadge({ score }: { score?: number | null }) {
  if (score === null || score === undefined) return <Badge tone="neutral">Quality not scored</Badge>;
  const tone = score >= 85 ? "accent" : score >= 70 ? "gold" : "danger";
  return <Badge tone={tone}>Quality {score.toFixed(0)}/100</Badge>;
}

export function Callout({ children, tone = "", title }: { children: ReactNode; tone?: string; title?: string }) {
  return (
    <div className={`callout ${tone}`}>
      {title && <strong>{title}</strong>}
      {title && <br />}
      {children}
    </div>
  );
}

export function Caveats({ items }: { items?: string[] }) {
  if (!items?.length) return null;
  return (
    <ul className="caveats">
      {items.map((item, i) => (
        <li key={i}>{item}</li>
      ))}
    </ul>
  );
}

export function KpiGrid({ items }: { items: any[] }) {
  if (!items?.length) return null;
  return (
    <div className="kpi-grid">
      {items.map((kpi) => (
        <div className="kpi" key={kpi.key ?? kpi.label}>
          <div className="kpi-label">{kpi.label}</div>
          <div className="kpi-value">{fmtKpi(kpi)}</div>
          {kpi.unit && <div className="kpi-unit">{kpi.unit}</div>}
          {kpi.basis && <div className="kpi-basis">{kpi.basis}</div>}
        </div>
      ))}
    </div>
  );
}

export function DataTable({
  columns,
  rows,
  maxHeight,
  empty = "No rows",
}: {
  columns: { key: string; label: string; num?: boolean; render?: (row: any) => ReactNode }[];
  rows: any[];
  maxHeight?: number;
  empty?: string;
}) {
  if (!rows?.length) return <div className="empty">{empty}</div>;
  return (
    <div className="table-wrap" style={maxHeight ? { maxHeight } : undefined}>
      <table className="data">
        <thead>
          <tr>
            {columns.map((col) => (
              <th key={col.key} className={col.num ? "num" : ""}>
                {col.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, idx) => (
            <tr key={idx}>
              {columns.map((col) => (
                <td key={col.key} className={col.num ? "num" : ""}>
                  {col.render ? col.render(row) : fmt(row[col.key])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Loading({ label = "Computing…" }: { label?: string }) {
  return (
    <div className="loading-row">
      <span className="spinner" /> {label}
    </div>
  );
}

export function ErrorBox({ message }: { message: string }) {
  return <div className="error">{message}</div>;
}

export function StateBlock({
  loading,
  error,
  children,
  label,
}: {
  loading: boolean;
  error: string | null;
  children: ReactNode;
  label?: string;
}) {
  if (loading) return <Loading label={label} />;
  if (error) return <ErrorBox message={error} />;
  return <>{children}</>;
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <h3>{title}</h3>
      {children}
    </div>
  );
}

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="field">
      <span>{label}</span>
      {children}
    </label>
  );
}

export function Select({
  label,
  value,
  onChange,
  options,
  placeholder,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: { value: string; label: string }[];
  placeholder?: string;
}) {
  return (
    <Field label={label}>
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        {placeholder && <option value="">{placeholder}</option>}
        {options.map((opt) => (
          <option key={opt.value} value={opt.value}>
            {opt.label}
          </option>
        ))}
      </select>
    </Field>
  );
}

export function InsightBlock({ insight, rank }: { insight: any; rank?: number }) {
  return (
    <div className="insight">
      <div className="row" style={{ marginBottom: 4 }}>
        {rank !== undefined && <Badge tone="gold">#{rank}</Badge>}
        <Badge tone="neutral">{insight.category}</Badge>
        <Badge tone="neutral">score {insight.score}</Badge>
        {insight.confidence && <Badge tone="accent">{insight.confidence} confidence</Badge>}
      </div>
      <div className="q">{insight.question}</div>
      <p>{insight.interpretation}</p>
      <p className="small muted" style={{ marginBottom: 2 }}>
        <strong>Method:</strong> {insight.method}
        {insight.variables?.filter(Boolean).length ? ` · Variables: ${insight.variables.filter(Boolean).join(", ")}` : ""}
      </p>
      <Caveats items={insight.limitations} />
    </div>
  );
}
