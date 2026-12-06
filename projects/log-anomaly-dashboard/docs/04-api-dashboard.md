# Fase 5 · API y dashboard

API FastAPI de solo lectura sobre los artefactos de Fase 4 y dashboard React +
TypeScript + Chart.js. El modelo se carga **una vez** al arrancar; ninguna
petición reentrena ni puntúa un modelo nuevo. La estrategia de alerta es **top-k
diario** (10 por nivel por defecto), configurable con `ALERTS_PER_DAY`.

## Arquitectura

```text
backend/data/access_logs.csv ──┐
backend/ml/artifacts/*.joblib ─┼─> app.service.build_service()  (startup)
                               │      ├─ scores de todas las ventanas
                               │      ├─ rank diario + is_alert top-k
                               │      └─ links window_id → request_id
                               ▼
                        FastAPI (/health /metrics /series /anomalies)
                               ▲
                               │ fetch JSON
                        React + Chart.js
```

## Arranque

```bash
# 1) datos + modelo (si no existen)
cd backend
.venv/bin/python -m loggen
.venv/bin/python -m ml.train

# 2) API en http://127.0.0.1:8000
.venv/bin/python -m uvicorn app.main:app --reload

# 3) dashboard en http://127.0.0.1:5173
cd ../frontend
npm install
npm run dev
```

Build de producción del frontend:

```bash
cd frontend
npm run build          # tsc --noEmit + vite build
npm run preview
```

Variables de entorno:

| Variable | Default | Uso |
|---|---|---|
| `LOGS_CSV` | `backend/data/access_logs.csv` | CSV de entrada |
| `ARTIFACTS_DIR` | `backend/ml/artifacts` | modelos y reporte |
| `ALERTS_PER_DAY` | `10` | top-k diario por nivel |
| `ALLOWED_ORIGINS` | `*` | CORS (coma-separado en producción) |
| `VITE_API_URL` | `http://127.0.0.1:8000` | URL de la API en el frontend |

## Endpoints

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/health` | estado, niveles y rango del dataset |
| GET | `/metrics` | KPIs, alertas/día, umbrales, evaluación de Fase 4 |
| GET | `/series` | serie global minuto a minuto con score y marcadores |
| GET | `/anomalies` | alertas filtrables y paginadas |
| GET | `/anomalies/{window_id}` | detalle + features + peticiones enlazadas |

### `/series`

Parámetros: `start`, `end` (ISO-8601). Devuelve una fila por minuto global:
`n_requests`, `score`, `daily_rank`, `is_alert`, `is_injected`.

### `/anomalies`

| Parámetro | Valores | Default |
|---|---|---|
| `level` | `entity`, `global`, `both` | `entity` |
| `start`, `end` | ISO-8601 | sin filtro |
| `scenario` | p. ej. `path_scan` | sin filtro |
| `min_score` | float | sin filtro |
| `alert_only` | bool | `true` |
| `static_only` | bool | `false` |
| `sort` | `score`, `time` | `score` |
| `limit` / `offset` | 1–500 / ≥0 | 50 / 0 |
| `explain` | bool | `true` |

`static_only=true` usa el umbral estático de train en lugar del top-k diario.
El campo `ground_truth` (`is_injected`, `kinds`) es sintético y se incluye solo
para la demo; el modelo nunca lo consume.

Ejemplo:

```bash
curl "http://127.0.0.1:8000/anomalies?level=entity&scenario=path_scan&limit=5"
curl "http://127.0.0.1:8000/anomalies/20260108T034900%7C192.0.2.79"
```

### `/anomalies/{window_id}`

Incluye las 5 features con mayor contribución (reset a la mediana de train),
todas las features crudas y las peticiones originales enlazadas por
`window_id → request_id`.

## Dashboard

- KPIs de ventanas, alertas, cobertura de escenarios y score máximo.
- Serie global con dos ejes: tráfico/minuto y score IF; marcadores rojos de
  alerta top-k y verdes de ground truth.
- Filtros por nivel, día, escenario, solo-alertas y orden.
- Tabla de alertas con score, rank diario y features que empujan.
- Panel de detalle con barras de contribución y tabla de peticiones enlazadas.

## Tests

```bash
cd backend
.venv/bin/python -m pytest tests -q     # 61 passed
uvx ruff check loggen ml app tests      # All checks passed
cd ../frontend && npm run build         # typecheck + build
```

`tests/test_api.py` cubre salud, métricas, serie, filtros, paginación, detalle,
404 y CORS.

## Limitaciones declaradas

- **Estado en memoria:** el dashboard carga el CSV completo y precalcula scores
  al arrancar. Para millones de ventanas haría falta una base de datos o un
  artefacto de scores precalculado.
- **Sin autenticación:** es una demo local; no exponer tal cual en Internet.
- **Top-k retrospectivo:** el presupuesto diario usa el ranking del día completo,
  no solo el pasado. Es una cola de revisión, no detección causal estricta.
- **Ground truth expuesto:** `is_injected` e `injected_kinds` existen porque el
  dataset es sintético; en producción no estarían disponibles.
- **Sin streaming:** reentrenamiento/reingesta programados quedan como trabajo
  futuro.
