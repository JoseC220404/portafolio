# Handoff · Log Anomaly Dashboard

Documento para continuar el proyecto en una conversación nueva. Resume lo
implementado, las decisiones que no deben romperse, los números del dataset y el
plan concreto de la fase 6.

**Ruta:** `/mnt/datos/Portafolio/projects/log-anomaly-dashboard`
**Estado:** Fases 1–6 completas (61 tests backend, `ruff`, build frontend, CI y
README de portafolio). Commit final incluido en el repositorio.
**Git:** el proyecto está *untracked* dentro del repo `/mnt/datos/Portafolio`; no
se ha hecho commit. No hay cambios en archivos existentes del portafolio.

---

## 1. Qué existe

```text
log-anomaly-dashboard/
├── README.md
├── .gitignore
├── docs/
│   ├── 01-fundamentos.md        # anomalías, comparativa, Isolation Forest
│   ├── 02-preprocesamiento.md   # ventanas, features, anti-leakage
│   ├── 03-modelo-evaluacion.md  # Fase 4: modelo, umbral, baseline, resultados
│   ├── 04-api-dashboard.md      # Fase 5: endpoints, top-k, runbook, límites
│   └── assets/dashboard.png     # Fase 6: captura real del dashboard
├── frontend/                    # React + TypeScript + Chart.js (Vite)
│   ├── src/                     # App, componentes, API client, tipos, estilos
│   ├── package.json
│   └── vite.config.ts
└── backend/
    ├── requirements.txt          # numpy, pandas, sklearn, joblib, fastapi, uvicorn, pydantic
    ├── requirements-dev.txt      # + pytest 9.2.0, httpx2 2.16.2
    ├── .venv/                    # ya creado (ignorado por git)
    ├── data/                     # CSV y manifiesto generados (ignorados)
    ├── loggen/                   # Fase 2: generador
    │   ├── config.py             # GenerationConfig validada
    │   ├── catalog.py            # rutas, UAs, estados
    │   ├── paths.py              # materialización de {id}
    │   ├── generator.py          # tráfico normal + ensamblado
    │   ├── scenarios.py          # 6 escenarios y manifiesto
    │   ├── cli.py                # python -m loggen
    │   └── __main__.py
    ├── ml/                       # Fases 3–4: features, modelo y evaluación
    │   ├── preprocess.py         # ventanas + 28/24 features + links
    │   ├── split.py              # corte temporal 70/15/15
    │   ├── dataset.py            # RobustScaler train-only + y_*
    │   ├── model.py              # Isolation Forest + umbral por presupuesto
    │   ├── baseline.py           # EWMA por entidad (n_requests, ratio_5xx)
    │   ├── evaluate.py           # recall, P@k, FPR, AUC, estabilidad, latencia
    │   ├── explain.py            # contribución por perturbación
    │   ├── train.py              # python -m ml.train (artefactos + reporte)
    │   └── artifacts/            # joblib + metadata + evaluation JSON
    ├── app/                      # Fase 5: FastAPI
    │   ├── main.py               # factory, CORS, rutas, lifespan
    │   ├── service.py            # carga artefactos, scores y top-k diario
    │   └── schemas.py            # Pydantic
    └── tests/                    # 61 tests passing
```

Comandos verificados:

```bash
cd backend
.venv/bin/python -m pytest tests -q          # 61 passed
uvx ruff check loggen ml app tests           # All checks passed
.venv/bin/python -m loggen                   # regenera data/access_logs.csv
.venv/bin/python -m ml.train                 # entrena, evalúa y guarda artefactos
.venv/bin/python -m uvicorn app.main:app     # API en 127.0.0.1:8000
cd ../frontend && npm run build              # tsc + vite build
```

## 2. Dataset por defecto

- `seed=42`, inicio `2026-01-05T00:00:00`, 7 días.
- **90 351 filas**, **2 476 anómalas (2,74 %)**.
- IPs en rangos TEST-NET (192.0.2/24, 198.51.100/24, 203.0.113/24).
- CSV: `backend/data/access_logs.csv`; manifiesto:
  `backend/data/access_logs.manifest.json`. Ambos ignorados por git.

Escenarios (día/hora, eventos): `traffic_spike` d1 10:20 (1 080),
`error_burst_5xx` d2 15:05 (360), `path_scan` d3 03:40 (250),
`credential_stuffing` d4 09:40 (600), `data_exfiltration` d5 03:10 (60),
`id_enumeration` d6 22:15 (126).

Columnas: `request_id, timestamp, ip, method, path, status, latency_ms, bytes,
user_agent, scenario, is_injected_anomaly`.
`scenario` e `is_injected_anomaly` son **solo ground truth de evaluación**.

## 3. Pipeline de features (no romper)

- Ventana de **60 s**; detección retrospectiva al cerrar la ventana.
- **Entidad:** `(minuto, ip)` con **≥ 2 peticiones**. El umbral 5 se descartó
  porque dejaba 176 ventanas, casi todas anómalas. Justificado en
  `docs/02-preprocesamiento.md`.
- **Global:** una fila por minuto observado.
- Números con el dataset por defecto:
  - Entidad: **5 635** ventanas (5 308 normales, 327 anómalas), 28 features,
    14 349 enlaces `window_id → request_id` (16 % de las peticiones; el resto son
    ventanas de 1 request cubiertas por el nivel global).
  - Global: **9 943** ventanas (58 anómalas), 24 features, 90 351 enlaces.
  - Split temporal: entidad train 4 571 / val 549 / test 515
    (positivos 314 / 6 / 7); global train 6 988 / val 1 479 / test 1 476.
- Anti-leakage: historial `cumcount/cumsum` y EWMA con `shift(1)`; scaler solo
  train; split nunca aleatorio; etiquetas fuera de la matriz.
- `is_anomalous`, `injected_events`, `injected_kinds` viven en `EVAL_COLUMNS`.
- `prepare_dataset` rechaza features que sean metadatos o etiquetas.
- Los CSV vacíos convierten `scenario` en NaN; `preprocess` lo normaliza a `""`.
- **Rendimiento:** no volver a usar `lambda s: s.quantile(0.95)` por grupo
  (~30 s); ya se usa `grouped["latency_ms"].quantile(0.95)`.

## 4. Fase 4 completada · Modelo y evaluación

Implementado en `ml/model.py`, `ml/baseline.py`, `ml/evaluate.py`,
`ml/explain.py` y `ml/train.py`; detalle en `docs/03-modelo-evaluacion.md`.

- IF 200 árboles, `max_samples=256`, `contamination="auto"`, `random_state=42`;
  fit solo con train; `score = -score_samples` (mayor = más anómalo).
- Umbral = cuantil `1 - budget` de scores de train (default 0.005), no
  `contamination`; se reporta alertas/día. El ranking es invariante a
  `contamination`.
- Baseline EWMA por entidad (`n_requests`, `ratio_5xx`, `span=60`, `shift(1)`)
  con el mismo presupuesto de alertas.
- Artefactos en `ml/artifacts/`: `{entity,global}_iforest.joblib` (~0.5 MB),
  metadata, evaluation JSON y `phase4_report.json`.
- Resultados test: entidad IF ROC-AUC 1.00 y P@10 0.70 vs EWMA 0.55/0.00.
  Global IF 0.927 vs EWMA 0.942: el baseline es competitivo y se conserva como
  señal complementaria (detecta `credential_stuffing` mejor que entidad).
- Estabilidad top-50 entre 5 semillas: Jaccard 0.761 (entity), 0.780 (global).
- Explicabilidad: `feature_contributions` resetea cada feature a la mediana de
  train y mide la caída del score (top-3 por ventana).
- Tests: 54 (38 previos + 16 de modelo, baseline, métricas, estabilidad,
  latencia y explicabilidad).

**Decisión adoptada para Fase 5.** El umbral estático de 0.5 % da 0 alertas en
test porque train tiene 6.9 % de ventanas anómalas y test 1.4 %: el ranking es
correcto pero el cuantil no transfiere. Se aprobó **top-k diario** (10 alertas
por día y nivel, `ALERTS_PER_DAY`), que mantiene el ranking de IF y un volumen
operativo predecible. El umbral estático queda como señal secundaria
(`static_alert`). A 3 % el IF por entidad recuperaba 7/7, pero ese punto no se
usa como validación.

## 5. Fase 5 completada · API + dashboard

Implementado en `backend/app/` (`main.py`, `service.py`, `schemas.py`),
`frontend/` (React + TypeScript + Chart.js con Vite) y
`docs/04-api-dashboard.md`.

- **Estrategia aprobada:** top-k diario, `k=10` por nivel, configurable con
  `ALERTS_PER_DAY`. Para cada día natural se marcan las `k` ventanas de mayor
  score; resuelve la deriva de prevalencia del umbral estático.
- API: `/health`, `/metrics`, `/series`, `/anomalies` (nivel, tiempo, escenario,
  score, top-k/estático, orden, paginación, `explain`) y `/anomalies/{id}` con
  features y peticiones enlazadas.
- El modelo se carga una vez en el `lifespan`; los scores de todas las ventanas
  se precalculan al arrancar. Ninguna petición reentrena.
- Frontend: KPIs, serie global con marcadores top-k/ground-truth, filtros por
  nivel/día/escenario, tabla de alertas y panel de detalle con barras de
  contribución y peticiones.
- Cobertura del top-k (10/día): **6/6 escenarios en entidad** y 5/6 en global
  (global no prioriza `id_enumeration`, que sí captura la entidad).
- `requirements.txt` incluye `fastapi==0.143.0`, `uvicorn[standard]==0.54.0`,
  `pydantic==2.14.1`; dev añade `httpx2==2.16.2` (Starlette actual).
- Verificación: 61 tests backend, `ruff` limpio y `npm run build` correcto.
- Limitaciones: estado en memoria (no BD/streaming), sin auth, top-k
  retrospectivo del día y ground truth sintético expuesto solo para la demo.

## 6. Fase 6 completada · Documentación y portafolio

- README nivel portafolio: badges, captura real del dashboard, arquitectura
  Mermaid, pipeline, modelo, evaluación honesta, runbook, artefactos y
  limitaciones.
- README raíz actualizado: tercer proyecto, contador de tests (162) y estructura.
  Tarjeta nueva en `docs/index.html` y métricas del sitio (03 proyectos, 162
  tests).
- `Makefile` raíz con targets `log-*` y job `log-anomaly-dashboard` en
  `.github/workflows/ci.yml` (dataset determinista, pytest, ruff y build del
  frontend).
- Artefactos pequeños del modelo **versionados** (`*.joblib`, metadata,
  evaluation y `phase4_report.json`); datos CSV fuera del repo. Comando de
  reentrenamiento documentado en el README.
- Captura generada con la API y el frontend reales en `docs/assets/dashboard.png`.
- Verificación final: 61 tests, `ruff` limpio, `npm run build` y commit del
  proyecto.

## 7. Prompt original (histórico)

> **Estado:** ya ejecutado; se conserva como registro.
>
> Trabaja en `/mnt/datos/Portafolio/projects/log-anomaly-dashboard`. Lee
> `HANDOFF.md` y `docs/01-fundamentos.md`…`docs/04-api-dashboard.md` antes de
> tocar código. Las fases 1–5 están completas y probadas (61 tests backend +
> `npm run build`). Continúa **solo con la Fase 6**: README nivel portafolio con
> arquitectura Mermaid, runbook y capturas; actualizar README raíz, tarjeta en
> `docs/index.html`; añadir `Makefile` y `.github/workflows/ci.yml`; decidir
> versionado de artefactos; commit final. No leas archivos completos si basta
> `rg`; no reescribas archivos existentes; cambios quirúrgicos. Al terminar,
> resume y espera aprobación.
