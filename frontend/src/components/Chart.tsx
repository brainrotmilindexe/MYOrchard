import { useEffect, useRef } from "react";
import Plotly from "plotly.js-basic-dist-min";

const FONT = 'ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif';
const GRID = "#ecebe3";
const INK = "#35443c";
const ACCENT = "#3e7c59";
const BRAND = "#1b3a2f";
const GOLD = "#b8862f";

const baseLayout: any = {
  paper_bgcolor: "rgba(0,0,0,0)",
  plot_bgcolor: "rgba(0,0,0,0)",
  font: { family: FONT, size: 11, color: INK },
  margin: { l: 54, r: 18, t: 12, b: 46 },
  hovermode: "closest",
  showlegend: false,
  xaxis: { gridcolor: GRID, zeroline: false, linecolor: GRID, tickfont: { size: 10 } },
  yaxis: { gridcolor: GRID, zeroline: false, linecolor: GRID, tickfont: { size: 10 } },
};

function usePlot(data: any[], layout: any, height: number) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const node = ref.current;
    if (!node) return;
    Plotly.react(node, data, { ...baseLayout, ...layout, height }, {
      displayModeBar: false,
      responsive: true,
    });
    return () => {
      Plotly.purge(node);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [JSON.stringify(data), JSON.stringify(layout), height]);
  return ref;
}

export function BarChart({
  labels,
  values,
  height = 280,
  horizontal = false,
  color = ACCENT,
  yTitle,
  xTitle,
}: {
  labels: (string | number)[];
  values: number[];
  height?: number;
  horizontal?: boolean;
  color?: string;
  yTitle?: string;
  xTitle?: string;
}) {
  const data = [
    horizontal
      ? {
          type: "bar",
          orientation: "h",
          y: labels,
          x: values,
          marker: { color },
          hovertemplate: "%{y}: %{x:,.2f}<extra></extra>",
        }
      : {
          type: "bar",
          x: labels,
          y: values,
          marker: { color },
          hovertemplate: "%{x}: %{y:,.2f}<extra></extra>",
        },
  ];
  const layout = horizontal
    ? { xaxis: { gridcolor: GRID, title: xTitle }, yaxis: { automargin: true, title: yTitle } }
    : { xaxis: { automargin: true, title: xTitle }, yaxis: { gridcolor: GRID, title: yTitle } };
  const ref = usePlot(data, layout, height);
  return <div ref={ref} className="chart" />;
}

export function LineChart({
  x,
  series,
  height = 300,
  yTitle,
  xTitle,
}: {
  x: (string | number)[];
  series: { name: string; values: (number | null)[]; color?: string; dash?: string }[];
  height?: number;
  yTitle?: string;
  xTitle?: string;
}) {
  const data = series.map((s, i) => ({
    type: "scatter",
    mode: "lines+markers",
    name: s.name,
    x,
    y: s.values,
    line: { color: s.color ?? [ACCENT, BRAND, GOLD, "#7a8c84"][i % 4], width: 2, dash: s.dash ?? "solid" },
    marker: { size: 4 },
    hovertemplate: `${s.name}: %{y:,.2f}<extra></extra>`,
  }));
  const ref = usePlot(
    data,
    {
      showlegend: series.length > 1,
      legend: { orientation: "h", y: -0.2, font: { size: 10 } },
      xaxis: { gridcolor: GRID, title: xTitle },
      yaxis: { gridcolor: GRID, title: yTitle },
    },
    height
  );
  return <div ref={ref} className="chart" />;
}

export function ScatterChart({
  x,
  y,
  height = 300,
  color = ACCENT,
  xTitle,
  yTitle,
}: {
  x: number[];
  y: number[];
  height?: number;
  color?: string;
  xTitle?: string;
  yTitle?: string;
}) {
  const ref = usePlot(
    [
      {
        type: "scatter",
        mode: "markers",
        x,
        y,
        marker: { size: 5, color, opacity: 0.65 },
        hovertemplate: `(%{x:,.2f}, %{y:,.2f})<extra></extra>`,
      },
    ],
    { xaxis: { gridcolor: GRID, title: xTitle }, yaxis: { gridcolor: GRID, title: yTitle } },
    height
  );
  return <div ref={ref} className="chart" />;
}

export function HistogramChart({
  bins,
  height = 280,
}: {
  bins: { bin_start: number; bin_end: number; count: number }[];
  height?: number;
}) {
  const labels = bins.map((b) => (b.bin_start === b.bin_end ? `${b.bin_start}` : b.bin_start));
  const values = bins.map((b) => b.count);
  const data = [
    {
      type: "bar",
      x: labels,
      y: values,
      marker: { color: ACCENT },
      hovertemplate: `from %{x:,.2f}: %{y} records<extra></extra>`,
    },
  ];
  const ref = usePlot(
    data,
    { xaxis: { gridcolor: GRID, title: "Value (bin start)" }, yaxis: { gridcolor: GRID, title: "Records" }, bargap: 0.03 },
    height
  );
  return <div ref={ref} className="chart" />;
}

export function GroupedScatter({
  points,
  height = 340,
}: {
  points: { x: number; y: number; cluster: number }[];
  height?: number;
}) {
  const clusters = Array.from(new Set(points.map((p) => p.cluster))).sort((a, b) => a - b);
  const data = clusters.map((cluster) => ({
    type: "scatter",
    mode: "markers",
    name: `Cluster ${cluster}`,
    x: points.filter((p) => p.cluster === cluster).map((p) => p.x),
    y: points.filter((p) => p.cluster === cluster).map((p) => p.y),
    marker: { size: 5, opacity: 0.7 },
  }));
  const ref = usePlot(
    data,
    {
      showlegend: true,
      legend: { orientation: "h", y: -0.2, font: { size: 10 } },
      xaxis: { gridcolor: GRID, title: "PC1" },
      yaxis: { gridcolor: GRID, title: "PC2" },
    },
    height
  );
  return <div ref={ref} className="chart" />;
}
