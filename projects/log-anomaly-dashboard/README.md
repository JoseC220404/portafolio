# Log Anomaly Dashboard

[![CI](https://github.com/JoseC220404/portafolio/actions/workflows/ci.yml/badge.svg)](https://github.com/JoseC220404/portafolio/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.143-009485?logo=fastapi&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-1.9-F7931E?logo=scikitlearn&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=0b1220)
![Tests](https://img.shields.io/badge/tests-61%20passed-22c55e)

Detección **no supervisada** de anomalías en logs de servidor web. El proyecto
genera un dataset sintético reproducible, agrega el tráfico en ventanas de 60 s,
entrena un `Isolation Forest` por entidad y por servicio, y prioriza alertas con
un presupuesto operativo de **10 por nivel y día**. Una API FastAPI sirve los
scores precalculados y un dashboard React + Chart.js permite revisar la serie,
filtrar alertas y explicar cada una por contribución de features.

> Parte del [portafolio](https://github.com/JoseC220404/portafolio).
> **Decisiones y evaluación:** [`docs/01-fundamentos.md`](docs/01-fundamentos.md) ·
> [`docs/02-preprocesamiento.md`](docs/02-preprocesamiento.md) ·
> [`docs/03-modelo-evaluacion.md`](docs/03-modelo-evaluacion.md) ·
> [`docs/04-api-dashboard.md`](docs/04-api-dashboard.md).

![Dashboard con la serie global, alertas top-k y detalle explicado](docs/assets/dashboard.png)

## Qué hace

- Genera **90 351 eventos** web en 7 días, con **2 476 filas anómalas (2,74 %)**
  repartidas en 6 escenarios: pico volumétrico, ráfaga 5xx, escaneo de rutas,
  credential stuffing, exfiltración y enumeración de IDs.
- Construye dos matrices complementarias: **5 635 ventanas por entidad**
  (`minuto, ip`, ≥ 2 peticiones, 28 features) y **9 943 ventanas globales**
  (una por minuto observado, 24 features).
- Entrena `IsolationForest(n_estimators=200, max_samples=256)` solo con train y
  usa `score = -score_samples` como ranking (mayor ⇒ más anómalo).
- Convierte el score en una cola de revisión manejable con **top-k diario**:
  las 10 ventanas con mayor score de cada día y nivel (`ALERTS_PER_DAY`).
- Expone `/health`, `/metrics`, `/series`, `/anomalies` y
  `/anomalies/{window_id}`; el modelo se carga **una vez** al arrancar y nunca se
  reentrena por petición.
- Explica cada alerta con las features que más empujan el score y enlaza la
  ventana agregada con las peticiones originales (`window_id → request_id`).

## Arquitectura

```mermaid
flowchart LR
    A[loggen<br/>generador determinista] --> B[CSV 90 351 eventos<br/>+ manifiesto de escenarios]
    B --> C[Ventanas de 60 s<br/>entidad 28 features · global 24]
    C --> D[Split temporal 70/15/15<br/>RobustScaler solo train]
    D --> E[Isolation Forest<br/>entity + global]
    E --> F[Score + top-k diario<br/>10 alertas/día/nivel]
    F --> G[FastAPI<br/>scores precalculados en memoria]
    G --> H[React + TypeScript<br/>Chart.js]
    B -. ground truth solo evaluación .-> I[Recall · P@k · FPR · latencia · Jaccard]
    E -. ground truth solo evaluación .-> I
```

El pipeline tiene dos niveles deliberadamente separados:

| Nivel | Granularidad | Qué detecta | Uso en el dashboard |
|---|---|---|---|
| `entity` | `(minuto, ip)` con ≥ 2 peticiones | escaneos, fuerza bruta, enumeración, exfiltración | tabla de alertas y detalle |
| `global` | minuto observado | picos, ráfagas 4xx/5xx, caídas y credential stuffing agregado | serie temporal principal |

La división no es cosmética: `credential_stuffing` se ve mejor agregado (global)
y la entidad aporta la trazabilidad por IP. Se mantienen los dos niveles porque
cada uno cubre un punto ciego del otro.

## Resultados

Dataset por defecto: `seed=42`, 7 días desde `2026-01-05T00:00:00`, 90 351
eventos. Split temporal: entidad 4 571 / 549 / 515 y global 6 988 / 1 479 /
1 476 (train / validación / test).

### Cobertura operativa con top-k diario (10/día/nivel)

| Nivel | Ventanas | Alertas top-k | Inyectadas detectadas | Recall | Escenarios cubiertos |
|---|---:|---:|---:|---:|---:|
| `entity` | 5 635 | 70 | 51 / 327 | 15,6 % | **6 / 6** |
| `global` | 9 943 | 70 | 39 / 58 | 67,2 % | 5 / 6 |

El top-k es un **presupuesto de revisión**, no un clasificador: no pretende
recuperar todas las ventanas anómalas, sino ordenar las más sospechosas. La
entidad cubre los 6 escenarios; global no prioriza `id_enumeration`, que sí
captura la entidad. Esa complementariedad es la razón de mantener ambos niveles.

### Ranking en test (diagnóstico, no métrica de despliegue)

| Nivel | Modelo | ROC-AUC | P@10 | Alertas con umbral estático 0,5 % |
|---|---|---:|---:|---:|
| `entity` | Isolation Forest | **1,000** | **0,70** | 0 |
| `entity` | EWMA baseline | 0,549 | 0,00 | 5 |
| `global` | Isolation Forest | 0,927 | 0,00 | 0 |
| `global` | EWMA baseline | **0,942** | 0,04 | 8 |

Lectura honesta: el ranking de IF por entidad es perfecto en test (las 7
anomalías están entre las 10 primeras), pero el umbral estático de train no
transfiere porque la prevalencia baja de 6,9 % en train a 1,4 % en test. Por eso
la alerta principal es top-k diario y el umbral estático queda como señal
secundaria (`static_alert`). En global el baseline EWMA es competitivo; no se
oculta: se conserva como señal complementaria, sobre todo para
`credential_stuffing`, que la entidad detecta peor.

Estabilidad del top-50 entre 5 semillas: Jaccard medio **0,761** (`entity`) y
**0,780** (`global`). El detalle completo, el barrido de presupuesto y la matriz
de latencia están en [`docs/03-modelo-evaluacion.md`](docs/03-modelo-evaluacion.md).

## Dataset y escenarios

Columnas: `request_id, timestamp, ip, method, path, status, latency_ms, bytes,
user_agent, scenario, is_injected_anomaly`. Las dos últimas son **solo ground
truth de evaluación**; el modelo no las lee. Las IPs usan rangos TEST-NET
(RFC 5737), no direcciones reales.

| Escenario | Inicio | Eventos | Firma |
|---|---|---:|---|
| `traffic_spike` | d1 10:20 | 1 080 | 4 IPs bot a 90 req/min, `429`/`503` |
| `error_burst_5xx` | d2 15:05 | 360 | checkout con 100 % `500` y latencia ×10 |
| `path_scan` | d3 03:40 | 250 | rutas sensibles e inexistentes, `404/403/401` |
| `credential_stuffing` | d4 09:40 | 600 | 40 IPs, `POST /login`, 92 % `401`, cadencia fija |
| `data_exfiltration` | d5 03:10 | 60 | export nocturno, respuestas de 2–8 MB |
| `id_enumeration` | d6 22:15 | 126 | IDs de producto secuenciales, `200` |

El CSV y el manifiesto **no se versionan**: se regeneran de forma determinista
con `python -m loggen`. El manifiesto guarda la configuración, el recuento y la
ventana de cada escenario.

## Pipeline y anti-leakage

- **Ventana cerrada:** cada fila agrega solo eventos de `[window_start,
  window_end)` y se puntúa al cerrar el minuto.
- **Historial pasado:** `ip_prior_windows` y `ip_prior_requests` usan
  `cumcount`/`cumsum` desplazados; la ventana actual no se cuenta.
- **Baseline pasado:** `burst_ratio` usa una EWMA con `shift(1)`.
- **Split temporal:** train < val < test por `window_start`; nunca aleatorio.
- **Escalado solo con train:** `RobustScaler` se ajusta con train y transforma
  val/test. Un test perturba test y verifica que el escalador no cambia.
- **Etiquetas fuera de la matriz:** `is_anomalous`, `injected_events` e
  `injected_kinds` viven en `EVAL_COLUMNS`; `prepare_dataset` rechaza usarlas
  como features.
- **Cobertura declarada:** la entidad ve 14 349 de 90 351 peticiones (16 %); el
  resto son ventanas de un request cubiertas por el nivel global.

## Modelo y estrategia de alerta

```python
IsolationForest(
    n_estimators=200,
    max_samples=256,
    contamination="auto",   # solo fija offset_; no se usa para alertar
    random_state=42,
)
```

- Se ajusta **solo con `X_train`**; `score = -score_samples`.
- `contamination` no reordena `score_samples`; el umbral estático se calcula por
  presupuesto (`np.quantile(train_scores, 1 - budget)`, 0,5 % por defecto).
- La alerta principal es **top-k diario**: para cada día natural y nivel se
  marcan las `k` ventanas de mayor score. Resuelve la deriva de prevalencia y
  hace predecible el volumen de revisión.
- El umbral estático de train se expone como `static_alert`; no se elimina
  porque es útil como referencia y para comparar con la evaluación de Fase 4.
- El coste asumido: el top-k usa el ranking del día completo, no solo el
  pasado. Es una cola de revisión retrospectiva, no detección causal estricta.

## API y dashboard

```bash
cd backend
.venv/bin/python -m uvicorn app.main:app --reload   # http://127.0.0.1:8000

cd ../frontend
npm install
npm run dev                                          # http://127.0.0.1:5173
```

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/health` | estado, niveles y rango del dataset |
| GET | `/metrics` | KPIs, alertas/día, umbrales y evaluación de Fase 4 |
| GET | `/series` | serie global minuto a minuto con score y marcadores |
| GET | `/anomalies` | alertas filtrables y paginadas |
| GET | `/anomalies/{window_id}` | detalle, features y peticiones enlazadas |

Variables de entorno:

| Variable | Default | Uso |
|---|---|---|
| `LOGS_CSV` | `backend/data/access_logs.csv` | CSV de entrada |
| `ARTIFACTS_DIR` | `backend/ml/artifacts` | modelos y reporte |
| `ALERTS_PER_DAY` | `10` | top-k diario por nivel |
| `ALLOWED_ORIGINS` | `*` | CORS; en producción, lista coma-separada |
| `VITE_API_URL` | `http://127.0.0.1:8000` | URL de la API en el frontend |

Ejemplos:

```bash
curl -s http://127.0.0.1:8000/health
curl -s "http://127.0.0.1:8000/anomalies?level=entity&scenario=path_scan&limit=5"
curl -s "http://127.0.0.1:8000/anomalies/20260108T034900%7C192.0.2.79"
```

El dashboard incluye KPIs, serie global con dos ejes (tráfico y score), filtros
por nivel/día/escenario, tabla de alertas con rank diario y un panel de detalle
con barras de contribución y peticiones originales. El campo `ground_truth` se
muestra solo porque el dataset es sintético; en producción no existiría.

## Quickstart reproducible

Requisitos: Python 3.14, Node 22.12+ (o 20.19+) y `npm`. Vite 8 no arranca
con versiones anteriores de Node.

```bash
cd projects/log-anomaly-dashboard/backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt

python -m loggen          # CSV + manifiesto deterministas
python -m ml.train        # entrena, evalúa y escribe artefactos
python -m pytest tests -q # 61 tests

python -m uvicorn app.main:app --reload
```

En otra terminal:

```bash
cd projects/log-anomaly-dashboard/frontend
npm install
npm run dev               # http://127.0.0.1:5173
```

Build de producción:

```bash
npm run build             # tsc --noEmit + vite build
npm run preview
```

Desde la raíz del portafolio también existen atajos:

```bash
make log-install      # crea el venv e instala dependencias
make log-data         # python -m loggen
make log-train        # python -m ml.train
make log-test         # pytest
make log-lint         # ruff
make log-api          # uvicorn
make log-frontend     # npm install + vite dev
make log-build        # npm install + build
```

## Reentrenamiento y artefactos

Los artefactos pequeños **sí se versionan** en `backend/ml/artifacts/`:

| Archivo | Contenido | Tamaño aproximado |
|---|---|---:|
| `{entity,global}_iforest.joblib` | `IsolationForest` + `RobustScaler` + contrato de features | 0,5–0,6 MB cada uno |
| `{entity,global}_metadata.json` | features, umbral, presupuesto y parámetros | ~1 KB |
| `{entity,global}_evaluation.json` | métricas, estabilidad, latencia y top-20 | ~33 KB |
| `phase4_report.json` | resumen de ambos niveles | ~8 KB |

El CSV (17 MB) queda fuera del repo. Para regenerar modelo y artefactos:

```bash
cd backend
python -m loggen
python -m ml.train
```

Si cambias features, semilla o generador, reentrena y actualiza en el mismo
commit los artefactos y las cifras de `docs/03-modelo-evaluacion.md`. La API
carga esos archivos al arrancar; no hay entrenamiento por petición.

## Tests y CI

```bash
cd backend
python -m pytest tests -q       # 61 passed
python -m ruff check loggen ml app tests

cd ../frontend
npm run build                   # typecheck estricto + build
```

La CI de GitHub Actions instala dependencias, genera el dataset, ejecuta
`pytest`, `ruff` y el build del frontend. `tests/test_api.py` cubre salud,
métricas, serie, filtros, paginación, detalle, 404 y CORS.

## Estructura

```text
log-anomaly-dashboard/
├── README.md
├── docs/
│   ├── 01-fundamentos.md
│   ├── 02-preprocesamiento.md
│   ├── 03-modelo-evaluacion.md
│   ├── 04-api-dashboard.md
│   └── assets/dashboard.png
├── backend/
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   ├── loggen/                  # generador determinista
│   ├── ml/                      # features, modelo, evaluación y artefactos
│   ├── app/                     # FastAPI
│   ├── tests/                   # 61 tests
│   └── data/                    # CSV generado (ignorado)
└── frontend/
    ├── src/                     # React + TypeScript + Chart.js
    ├── package.json
    └── vite.config.ts
```

## Decisiones de diseño

- **Determinismo total:** un único `numpy.random.Generator(PCG64(seed))` alimenta
  IPs, rutas, estados y escenarios. Misma semilla ⇒ mismo CSV.
- **Anomalías que conviven con el tráfico normal:** los escenarios usan el
  mismo pool de IPs, así que detectar exige combinar señales, no mirar un flag.
- **Etiquetas separadas:** el ground truth va en columnas propias y en el
  manifiesto; nunca se mezcla con las features.
- **Datos fuera del repo, artefactos dentro:** el CSV es reproducible y pesado;
  los modelos son pequeños y hacen que la demo arranque sin reentrenar.
- **Ranking, no probabilidad:** el score se usa para ordenar y elegir un
  presupuesto de alertas; no se presenta como probabilidad calibrada.

## Limitaciones declaradas

- **Estado en memoria:** el dashboard carga el CSV completo y precalcula scores
  al arrancar. Para millones de ventanas haría falta una base de datos o un
  artefacto de scores precalculado.
- **Sin autenticación:** es una demo local; no exponer tal cual en Internet.
- **Top-k retrospectivo:** el presupuesto diario usa el ranking del día completo,
  no solo el pasado.
- **Ground truth expuesto:** `is_injected` e `injected_kinds` existen porque el
  dataset es sintético; en producción no estarían disponibles.
- **Sin streaming:** la reingesta y el reentrenamiento programados quedan como
  trabajo futuro.
- **Prevalencia y umbral:** el umbral estático de train no transfiere a test; el
  top-k lo sustituye como señal operativa, no como detector perfecto.
- **Anomalías locales:** IF separa por ejes; combinaciones sutiles pueden quedar
  fuera. Los ratios e interacciones de features lo mitigan, no lo eliminan.

## Referencias

- Liu, Ting & Zhou (2008). *Isolation Forest*. ICDM.
- Liu, Ting & Zhou (2012). *Isolation-Based Anomaly Detection*. ACM TKDD.
- Chandola, Banerjee & Kumar (2009). *Anomaly Detection: A Survey*. ACM CSUR.
- Goldstein & Uchida (2016). *A Comparative Evaluation of Unsupervised Anomaly
  Detection Algorithms for Multivariate Data*. PLoS ONE.
