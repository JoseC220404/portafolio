import type { Health, MetricsResponse } from "../types";

interface Props {
  health: Health | null;
  metrics: MetricsResponse | null;
}

function percent(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : `${(value * 100).toFixed(1)} %`;
}

export function KpiGrid({ health, metrics }: Props) {
  const entity = metrics?.levels.entity;
  const global = metrics?.levels.global;

  const cards = [
    {
      label: "Ventanas analizadas",
      value: entity && global ? (entity.n_windows + global.n_windows).toLocaleString("es-ES") : "—",
      detail:
        entity && global
          ? `${entity.n_windows.toLocaleString("es-ES")} entidad · ${global.n_windows.toLocaleString("es-ES")} global`
          : "cargando",
    },
    {
      label: "Presupuesto de alertas",
      value: metrics ? `${metrics.alerts_per_day}/día` : "—",
      detail: "top-k diario adaptativo por nivel",
    },
    {
      label: "Alertas generadas",
      value: entity && global ? (entity.n_alerts_topk + global.n_alerts_topk).toLocaleString("es-ES") : "—",
      detail: entity ? `${entity.n_alerts_topk} entidad · ${global?.n_alerts_topk ?? 0} global` : "cargando",
    },
    {
      label: "Recall top-k (entidad)",
      value: percent(entity?.recall_topk),
      detail: entity
        ? `${entity.injected_detected_topk}/${entity.n_injected} ventanas inyectadas`
        : "cargando",
    },
    {
      label: "Escenarios cubiertos (entidad)",
      value: entity
        ? `${entity.scenarios_detected_topk.length}/${entity.scenarios.length}`
        : "—",
      detail: entity
        ? `${entity.scenarios_detected_topk.join(", ") || "sin alertas"}`
        : "cargando",
    },
    {
      label: "Periodo",
      value: metrics ? `${metrics.date_range.days} días` : "—",
      detail: health?.dataset_start
        ? `${health.dataset_start.slice(0, 10)} → ${health.dataset_end?.slice(0, 10) ?? ""}`
        : "cargando",
    },
  ];

  return (
    <section className="kpi-grid" aria-label="Indicadores del modelo">
      {cards.map((card) => (
        <article className="kpi-card" key={card.label}>
          <span className="kpi-label">{card.label}</span>
          <strong className="kpi-value">{card.value}</strong>
          <span className="kpi-detail">{card.detail}</span>
        </article>
      ))}
    </section>
  );
}
