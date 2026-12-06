import { useCallback, useEffect, useMemo, useState } from "react";

import { API_URL, fetchAnomalies, fetchAnomalyDetail, fetchHealth, fetchMetrics, fetchSeries } from "./api";
import { AnomalyTable } from "./components/AnomalyTable";
import { DetailPanel } from "./components/DetailPanel";
import { KpiGrid } from "./components/KpiGrid";
import { TimelineChart } from "./components/TimelineChart";
import type {
  AnomalyDetail,
  AnomalyFilters,
  AnomalyListResponse,
  Health,
  MetricsResponse,
  SeriesResponse,
} from "./types";

const INITIAL_FILTERS: AnomalyFilters = {
  level: "entity",
  day: "",
  scenario: "",
  alertOnly: true,
  sort: "score",
};

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "Error inesperado";
}

export default function App() {
  const [health, setHealth] = useState<Health | null>(null);
  const [metrics, setMetrics] = useState<MetricsResponse | null>(null);
  const [series, setSeries] = useState<SeriesResponse | null>(null);
  const [loadingData, setLoadingData] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [filters, setFilters] = useState<AnomalyFilters>(INITIAL_FILTERS);
  const [anomalies, setAnomalies] = useState<AnomalyListResponse | null>(null);
  const [anomaliesLoading, setAnomaliesLoading] = useState(false);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<AnomalyDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setLoadingData(true);
    Promise.all([fetchHealth(), fetchMetrics(), fetchSeries()])
      .then(([nextHealth, nextMetrics, nextSeries]) => {
        if (cancelled) return;
        setHealth(nextHealth);
        setMetrics(nextMetrics);
        setSeries(nextSeries);
      })
      .catch((reason: unknown) => {
        if (!cancelled) setError(`No se pudo cargar el dashboard: ${errorMessage(reason)}`);
      })
      .finally(() => {
        if (!cancelled) setLoadingData(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    setAnomaliesLoading(true);
    fetchAnomalies(filters)
      .then((response) => {
        if (!cancelled) setAnomalies(response);
      })
      .catch((reason: unknown) => {
        if (!cancelled) setError(`No se pudieron cargar las alertas: ${errorMessage(reason)}`);
      })
      .finally(() => {
        if (!cancelled) setAnomaliesLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [filters]);

  const loadDetail = useCallback((windowId: string) => {
    setSelectedId(windowId);
    setDetailLoading(true);
    setDetail(null);
    fetchAnomalyDetail(windowId)
      .then(setDetail)
      .catch((reason: unknown) => setError(`No se pudo cargar el detalle: ${errorMessage(reason)}`))
      .finally(() => setDetailLoading(false));
  }, []);

  useEffect(() => {
    if (!anomalies) return;
    if (selectedId && anomalies.items.some((item) => item.window_id === selectedId)) {
      return;
    }
    const first = anomalies.items[0];
    if (first) {
      loadDetail(first.window_id);
    } else {
      setSelectedId(null);
      setDetail(null);
    }
  }, [anomalies, selectedId, loadDetail]);

  const days = useMemo(
    () =>
      metrics?.levels.entity?.daily_alert_counts.map((entry) => entry.day) ?? [],
    [metrics],
  );

  const updateFilter = <K extends keyof AnomalyFilters>(
    key: K,
    value: AnomalyFilters[K],
  ) => setFilters((current) => ({ ...current, [key]: value }));

  const entity = metrics?.levels.entity;
  const global = metrics?.levels.global;

  return (
    <main className="app-shell">
      <header className="hero">
        <div className="eyebrow">ML · SEGURIDAD · FASTAPI</div>
        <div className="hero-row">
          <div>
            <h1>Log Anomaly Dashboard</h1>
            <p className="subtitle">
              Isolation Forest sobre ventanas de logs web: ranking no supervisado,
              alertas top-k diarias y explicación por perturbación de features.
            </p>
          </div>
          <div className="status-box">
            <span className={health ? "dot dot-green" : "dot"} />
            <div>
              <strong>{health ? "API conectada" : "Conectando…"}</strong>
              <span className="mono small">{API_URL}</span>
            </div>
          </div>
        </div>
        <div className="hero-badges">
          <span className="pill">
            {metrics ? `${metrics.n_events.toLocaleString("es-ES")} eventos sintéticos` : "eventos sintéticos"}
          </span>
          <span className="pill">
            {metrics ? `${metrics.scenarios.length} escenarios` : "escenarios"}
          </span>
          <span className="pill">
            {metrics ? `${metrics.alerts_per_day} alertas/día` : "top-k diario"}
          </span>
          <span className="pill pill-ghost">score = ranking, no probabilidad</span>
        </div>
      </header>

      {error && (
        <div className="error-banner" role="alert">
          <span>{error}</span>
          <button onClick={() => setError(null)}>cerrar</button>
        </div>
      )}

      <KpiGrid health={health} metrics={metrics} />

      <TimelineChart series={series} />

      <div className="content-grid">
        <div className="left-column">
          <section className="panel filters-panel">
            <div className="panel-heading">
              <div>
                <h2>Filtros</h2>
                <p>
                  El presupuesto es operativo: las {metrics?.alerts_per_day ?? 10}{" "}
                  ventanas con mayor score de cada día y nivel.
                </p>
              </div>
              <button
                className="ghost-button"
                onClick={() => setFilters(INITIAL_FILTERS)}
              >
                Limpiar
              </button>
            </div>
            <div className="filters-grid">
              <label>
                <span>Nivel</span>
                <select
                  value={filters.level}
                  onChange={(event) =>
                    updateFilter("level", event.target.value as AnomalyFilters["level"])
                  }
                >
                  <option value="both">Entidad + global</option>
                  <option value="entity">Entidad (IP)</option>
                  <option value="global">Global (servicio)</option>
                </select>
              </label>
              <label>
                <span>Día</span>
                <select
                  value={filters.day}
                  onChange={(event) => updateFilter("day", event.target.value)}
                >
                  <option value="">Todos</option>
                  {days.map((day) => (
                    <option value={day} key={day}>
                      {day}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                <span>Escenario</span>
                <select
                  value={filters.scenario}
                  onChange={(event) => updateFilter("scenario", event.target.value)}
                >
                  <option value="">Todos</option>
                  {(metrics?.scenarios ?? []).map((scenario) => (
                    <option value={scenario} key={scenario}>
                      {scenario}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                <span>Orden</span>
                <select
                  value={filters.sort}
                  onChange={(event) =>
                    updateFilter("sort", event.target.value as AnomalyFilters["sort"])
                  }
                >
                  <option value="score">Score descendente</option>
                  <option value="time">Más recientes</option>
                </select>
              </label>
              <label className="checkbox-label">
                <input
                  type="checkbox"
                  checked={filters.alertOnly}
                  onChange={(event) => updateFilter("alertOnly", event.target.checked)}
                />
                <span>Solo alertas top-k</span>
              </label>
            </div>
          </section>

          <AnomalyTable
            items={anomalies?.items ?? []}
            total={anomalies?.total ?? 0}
            selectedId={selectedId}
            loading={anomaliesLoading}
            onSelect={loadDetail}
          />
        </div>

        <DetailPanel
          detail={detail}
          loading={detailLoading}
          onClose={() => {
            setSelectedId(null);
            setDetail(null);
          }}
        />
      </div>

      <footer className="footer">
        <span>
          Fase 5 · datos sintéticos con ground truth solo para evaluación. El
          modelo nunca ve `is_anomalous` ni `injected_kinds`.
        </span>
        <span className="mono small">
          {loadingData
            ? "cargando metadatos…"
            : `${entity?.n_windows.toLocaleString("es-ES") ?? "—"} ventanas entidad · ${
                global?.n_windows.toLocaleString("es-ES") ?? "—"
              } globales`}
        </span>
      </footer>
    </main>
  );
}
