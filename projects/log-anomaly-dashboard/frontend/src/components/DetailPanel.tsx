import type { AnomalyDetail } from "../types";

interface Props {
  detail: AnomalyDetail | null;
  loading: boolean;
  onClose: () => void;
}

const formatTime = (iso: string) => `${iso.slice(0, 10)} ${iso.slice(11, 19)}`;

function formatBytes(value: number): string {
  if (value >= 1_000_000) return `${(value / 1_000_000).toFixed(1)} MB`;
  if (value >= 1_000) return `${(value / 1_000).toFixed(1)} kB`;
  return `${value} B`;
}

function statusClass(status: number): string {
  if (status >= 500) return "status status-5xx";
  if (status >= 400) return "status status-4xx";
  return "status status-2xx";
}

export function DetailPanel({ detail, loading, onClose }: Props) {
  if (loading) {
    return (
      <aside className="panel detail-panel">
        <div className="chart-placeholder">Cargando explicación…</div>
      </aside>
    );
  }

  if (!detail) {
    return (
      <aside className="panel detail-panel detail-empty">
        <h2>Detalle de la alerta</h2>
        <p>
          Selecciona una fila de la tabla para ver las features que empujan el
          score, el ground truth sintético y las peticiones exactas enlazadas.
        </p>
      </aside>
    );
  }

  const maxContribution = Math.max(
    ...detail.top_features.map((feature) => Math.abs(feature.contribution)),
    0.0001,
  );
  const kinds = detail.ground_truth.kinds.split(",").filter(Boolean);

  return (
    <aside className="panel detail-panel">
      <div className="detail-header">
        <div>
          <span className="eyebrow">ventana seleccionada</span>
          <h2 className="mono detail-id">{detail.window_id}</h2>
        </div>
        <button className="close-button" onClick={onClose} aria-label="Cerrar detalle">
          ×
        </button>
      </div>

      <div className="detail-kpis">
        <div>
          <span>Score</span>
          <strong>{detail.score.toFixed(4)}</strong>
        </div>
        <div>
          <span>Rank diario</span>
          <strong>#{detail.daily_rank}</strong>
        </div>
        <div>
          <span>Peticiones</span>
          <strong>{detail.request_count}</strong>
        </div>
      </div>

      <p className="detail-meta">
        {formatTime(detail.window_start)} → {formatTime(detail.window_end)} ·{" "}
        {detail.level} · {detail.entity}
      </p>

      <div className="ground-truth-box">
        <span className={detail.ground_truth.is_injected ? "dot dot-green" : "dot"} />
        <div>
          <strong>
            {detail.ground_truth.is_injected
              ? "Anomalía inyectada (ground truth)"
              : "No inyectada en el dataset sintético"}
          </strong>
          <div className="badge-row">
            {kinds.length ? (
              kinds.map((kind) => (
                <span className="badge badge-green" key={kind}>
                  {kind}
                </span>
              ))
            ) : (
              <span className="muted">sin escenario asociado</span>
            )}
          </div>
        </div>
      </div>

      <h3>¿Por qué esta ventana?</h3>
      <p className="muted small">
        Contribución = caída del score al resetear la feature a la mediana de
        train. Positivo ⇒ empujaba hacia anómala.
      </p>
      <div className="feature-bars">
        {detail.top_features.map((feature) => (
          <div className="feature-row" key={feature.feature}>
            <div className="feature-label">
              <span>{feature.feature}</span>
              <b>{feature.contribution >= 0 ? "+" : ""}{feature.contribution.toFixed(3)}</b>
            </div>
            <div className="feature-track">
              <span
                className={feature.contribution >= 0 ? "bar bar-positive" : "bar bar-negative"}
                style={{
                  width: `${Math.max(
                    3,
                    (Math.abs(feature.contribution) / maxContribution) * 100,
                  )}%`,
                }}
              />
            </div>
            <span className="feature-values">
              valor {feature.value.toFixed(2)} · mediana {feature.reference.toFixed(2)}
            </span>
          </div>
        ))}
      </div>

      <h3>Peticiones enlazadas</h3>
      <p className="muted small">
        Trazabilidad directa desde la ventana agregada al `request_id` original.
      </p>
      <div className="requests-scroll">
        <table className="requests-table">
          <thead>
            <tr>
              <th>Hora</th>
              <th>Petición</th>
              <th>Estado</th>
              <th>Lat.</th>
              <th>Bytes</th>
            </tr>
          </thead>
          <tbody>
            {detail.linked_requests.map((request) => (
              <tr key={request.request_id}>
                <td className="mono">{request.timestamp.slice(11, 19)}</td>
                <td>
                  <span className="method">{request.method}</span>{" "}
                  <span className="mono path" title={request.path}>
                    {request.path}
                  </span>
                </td>
                <td>
                  <span className={statusClass(request.status)}>
                    {request.status}
                  </span>
                </td>
                <td>{request.latency_ms.toFixed(0)} ms</td>
                <td>{formatBytes(request.response_bytes)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </aside>
  );
}
