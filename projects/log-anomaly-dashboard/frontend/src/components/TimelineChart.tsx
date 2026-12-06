import { useMemo } from "react";
import type { ChartOptions } from "chart.js";
import { Line } from "react-chartjs-2";

import type { SeriesResponse } from "../types";

interface Props {
  series: SeriesResponse | null;
}

const shortTime = (iso: string) => `${iso.slice(5, 10)} ${iso.slice(11, 16)}`;

export function TimelineChart({ series }: Props) {
  const chart = useMemo(() => {
    const items = series?.items ?? [];
    const step = Math.max(1, Math.ceil(items.length / 4_000));
    const sampled = items.filter(
      (point, index) => index % step === 0 || point.is_alert || point.is_injected,
    );
    return {
      labels: sampled.map((point) => point.window_start),
      requests: sampled.map((point) => point.n_requests),
      scores: sampled.map((point) => point.score),
      alerts: sampled.map((point) => (point.is_alert ? point.score : null)),
      injected: sampled.map((point) => (point.is_injected ? point.score : null)),
      sampled: sampled.length,
      total: items.length,
    };
  }, [series]);

  const options: ChartOptions<"line"> = {
    responsive: true,
    maintainAspectRatio: false,
    animation: false,
    interaction: { mode: "index", intersect: false },
    plugins: {
      legend: {
        labels: { color: "#cbd5e1", boxWidth: 12, usePointStyle: true },
      },
      tooltip: {
        callbacks: {
          title: (items) => {
            const index = items[0]?.dataIndex;
            return index === undefined ? "" : (chart.labels[index] ?? "");
          },
        },
      },
    },
    scales: {
      x: {
        ticks: {
          color: "#94a3b8",
          maxTicksLimit: 12,
          autoSkip: true,
          callback: (_value, index) => {
            const label = chart.labels[index];
            return label ? label.slice(5, 16).replace("T", " ") : "";
          },
        },
        grid: { color: "rgba(148, 163, 184, 0.08)" },
      },
      y: {
        position: "left",
        title: { display: true, text: "peticiones/min", color: "#38bdf8" },
        ticks: { color: "#94a3b8" },
        grid: { color: "rgba(148, 163, 184, 0.08)" },
      },
      y1: {
        position: "right",
        title: { display: true, text: "score IF", color: "#fbbf24" },
        ticks: { color: "#fbbf24" },
        grid: { drawOnChartArea: false },
        suggestedMin: 0.3,
        suggestedMax: 0.85,
      },
    },
  };

  if (!series) {
    return <div className="chart-placeholder">Cargando serie temporal…</div>;
  }

  return (
    <section className="panel chart-panel">
      <div className="panel-heading">
        <div>
          <h2>Serie global y alertas</h2>
          <p>
            {chart.total.toLocaleString("es-ES")} minutos observados ·{" "}
            {chart.sampled.toLocaleString("es-ES")} puntos dibujados. Los
            marcadores rojos son el top-k diario; los verdes, el ground truth
            sintético.
          </p>
        </div>
        <span className="pill">score ordenable</span>
      </div>
      <div className="chart-wrap">
        <Line
          data={{
            labels: chart.labels,
            datasets: [
              {
                label: "peticiones/min",
                data: chart.requests,
                borderColor: "#38bdf8",
                backgroundColor: "rgba(56, 189, 248, 0.08)",
                borderWidth: 1.2,
                pointRadius: 0,
                tension: 0.2,
                fill: true,
                yAxisID: "y",
              },
              {
                label: "score Isolation Forest",
                data: chart.scores,
                borderColor: "rgba(251, 191, 36, 0.8)",
                borderWidth: 1,
                pointRadius: 0,
                tension: 0,
                yAxisID: "y1",
              },
              {
                label: "alerta top-k",
                data: chart.alerts,
                showLine: false,
                pointRadius: 4,
                pointHoverRadius: 7,
                pointBackgroundColor: "#ef4444",
                pointBorderColor: "#fecaca",
                yAxisID: "y1",
              },
              {
                label: "anomalía inyectada",
                data: chart.injected,
                showLine: false,
                pointStyle: "triangle",
                pointRadius: 4,
                pointBackgroundColor: "#22c55e",
                pointBorderColor: "#bbf7d0",
                yAxisID: "y1",
              },
            ],
          }}
          options={options}
        />
      </div>
      <p className="chart-footnote">
        {series.start && series.end
          ? `${shortTime(series.start)} → ${shortTime(series.end)}`
          : "Sin datos en el rango"}{" "}
        · umbral estático global {series.threshold.toFixed(4)} (solo referencia;
        la alerta principal es top-k diario).
      </p>
    </section>
  );
}
