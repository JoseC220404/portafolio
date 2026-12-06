import type { AnomalySummary } from "../types";

interface Props {
  items: AnomalySummary[];
  total: number;
  selectedId: string | null;
  loading: boolean;
  onSelect: (windowId: string) => void;
}

const formatTime = (iso: string) =>
  `${iso.slice(0, 10)} ${iso.slice(11, 16)}`;

function ScenarioBadges({ kinds }: { kinds: string }) {
  const values = kinds.split(",").filter(Boolean);
  if (!values.length) return <span className="muted">—</span>;
  return (
    <span className="badge-row">
      {values.map((kind) => (
        <span className="badge badge-green" key={kind}>
          {kind}
        </span>
      ))}
    </span>
  );
}

export function AnomalyTable({
  items,
  total,
  selectedId,
  loading,
  onSelect,
}: Props) {
  return (
    <section className="panel table-panel">
      <div className="panel-heading">
        <div>
          <h2>Alertas priorizadas</h2>
          <p>
            {total.toLocaleString("es-ES")} ventanas cumplen los filtros; se
            muestran {items.length}.
          </p>
        </div>
        {loading && <span className="pill pill-loading">actualizando…</span>}
      </div>

      {items.length === 0 && !loading ? (
        <div className="empty-state">
          No hay alertas con estos filtros. Prueba a subir el presupuesto en el
          backend o a quitar el filtro de escenario.
        </div>
      ) : (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Ventana</th>
                <th>Nivel</th>
                <th>Entidad</th>
                <th>Score</th>
                <th>Rank</th>
                <th>Req.</th>
                <th>5xx</th>
                <th>Ground truth</th>
                <th>Features que empujan</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr
                  key={item.window_id}
                  className={selectedId === item.window_id ? "selected" : ""}
                >
                  <td className="mono">{formatTime(item.window_start)}</td>
                  <td>
                    <span className="badge">{item.level}</span>
                  </td>
                  <td className="mono entity">{item.entity}</td>
                  <td>
                    <span className="score">{item.score.toFixed(4)}</span>
                  </td>
                  <td>
                    <span className="rank">#{item.daily_rank}</span>
                  </td>
                  <td>{item.n_requests.toFixed(0)}</td>
                  <td>{(item.ratio_5xx * 100).toFixed(0)} %</td>
                  <td>
                    <ScenarioBadges kinds={item.ground_truth.kinds} />
                  </td>
                  <td>
                    <span className="feature-chips">
                      {item.top_features.slice(0, 2).map((feature) => (
                        <span className="chip" key={feature.feature}>
                          {feature.feature}{" "}
                          <b>{feature.contribution >= 0 ? "+" : ""}{feature.contribution.toFixed(2)}</b>
                        </span>
                      ))}
                    </span>
                  </td>
                  <td>
                    <button
                      className="link-button"
                      onClick={() => onSelect(item.window_id)}
                    >
                      Ver
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
