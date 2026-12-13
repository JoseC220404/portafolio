# PROJECT_STATE — AI Dynamic Planner

**Ubicación:** `/mnt/datos/portafolio/ai-dynamic-planner`
**Última actualización:** 2026-12-13

## Objetivo
Planificador y Replanificador Dinámico de Procesos con IA. Dado un conjunto de tareas/contenedores y restricciones, genera un plan óptimo y lo **replanifica en tiempo real** ante eventos (retrasos, cambios de demanda, fallos), usando heurísticas de optimización (SCIP/ILP, ML para predicción de duraciones).

## Stack
- **Backend:** Python 3.11+, FastAPI, Pydantic v2, NumPy, Pandas, SciPy, scikit-learn, pytest.
- **Frontend:** React 19 + TypeScript + Vite 7 + Tailwind CSS 4 + Recharts (Fase 4).
- **Arquitectura:** `core/` (dominio puro, sin web) ← `api/` (adaptadores HTTP) ← `frontend/`.

## Estructura
```
ai-dynamic-planner/
├── PROJECT_STATE.md
├── README.md              # resumen, formulación LaTeX, guía Docker
├── LICENSE                # MIT
├── docker-compose.yml     # backend + frontend
├── backend/
│   ├── Dockerfile         # python:3.12-slim + healthcheck
│   ├── requirements.txt
│   ├── pytest.ini
│   ├── core/
│   │   ├── models.py      # dataclasses de dominio
│   │   ├── optimizer.py   # SSGS RCPSP (plan + replan)
│   │   ├── predictor.py   # RandomForest duracion/merma + incertidumbre
│   │   └── simulator.py   # Monte Carlo, cuello de botella, plan IA
│   ├── api/
│   │   ├── schemas.py     # Pydantic + DEFAULT_SCENARIO
│   │   └── main.py        # FastAPI + CORS + endpoints
│   └── tests/
│       ├── test_optimizer.py
│       ├── test_ai_module.py
│       └── test_api.py
└── frontend/
    ├── Dockerfile         # node:22 build + nginx:1.27
    ├── nginx.conf         # SPA + proxy /api → backend:8000
    ├── package.json
    ├── vite.config.ts       # react + tailwind plugins
    ├── index.html
    └── src/
        ├── main.tsx
        ├── index.css
        ├── App.tsx          # estado + flujo plan → replan
        ├── api.ts           # fetch tipado a /api
        ├── types.ts         # contratos espejo de la API
        └── components/
            ├── ControlPanel.tsx
            ├── KpiCards.tsx
            ├── GanttChart.tsx
            └── UtilizationChart.tsx
```

## Principios de diseño
- **core separado de api:** `core/` no importa FastAPI ni Pydantic; recibe/retorna dataclasses o dicts.
- **api delgado:** solo validación (Pydantic), orquestación de casos de uso y serialización.
- **determinismo + seeds** en algoritmos con aleatoriedad (tests reproducibles).
- **replanificación incremental:** costo marginal al re-optimizar, no reconstruir todo.

## Fases
| Fase | Descripción | Estado |
|------|-------------|--------|
| 0 | Estructura, requirements, PROJECT_STATE | ✅ Completada |
| 1 | Modelo de dominio + motor RCPSP (plan/replan) + tests | ✅ Completada |
| 2 | IA predictiva (`predictor`) + simulación Monte Carlo (`simulator`) + tests | ✅ Completada |
| 3 | API FastAPI + esquemas Pydantic + tests | ✅ Completada |
| 4 | Frontend React/TS (Gantt + replanificación interactiva) | ✅ Completada |
| 5 | Docker (backend/frontend/compose) + README profesional con formulación LaTeX | ✅ Completada |

## Contratos de datos (Fase 1)

### Modelos — `backend/core/models.py`
| Modelo | Campos |
|--------|--------|
| `Resource` | `id, name, capacity_per_period=1.0` (>0) |
| `ProcessStage` | `id, name, base_duration, required_resource, base_waste_rate=0.0 [0,1), previous_stage_id=None` |
| `Disruption` | `start_period:int>=0, stage_id, delay_factor=1.0>0, new_resource_capacity=None` |
| `ScheduledStage` | `stage_id, resource_id, start:int, end:int, duration:int, frozen:bool` |
| `Plan` | `entries: dict[str, ScheduledStage], makespan:int, target_demand, objective, feasible, warnings` |

### Motor — `backend/core/optimizer.py`
- `generate_base_plan(stages: list[ProcessStage], resources: list[Resource], target_demand: float = 1.0) -> Plan`
- `replan(base_plan: Plan, disruption: Disruption, stages, resources, target_demand=1.0, penalty_weight=1.0) -> Plan`
- Duraciones: `ceil(base_duration * target_demand / (1 - waste_rate))`.
- `replan` congela entradas con `end <= disruption.start_period` (`frozen=True`), aplica `delay_factor` a la etapa, ajusta capacidad del recurso si se indica, y minimiza `sum(retraso no congelado) + penalty_weight * max(0, makespan - base.makespan)`.
- SSGS con 3 prioridades topológicas (orden base, duración LIFO, start base); se queda con el menor objetivo.

### Formato de salida (`Plan.to_dict()`)
```json
{
  "makespan": 12,
  "target_demand": 1.0,
  "objective": 3.0,
  "feasible": true,
  "warnings": [],
  "schedule": [
    {"stage_id": "s1", "resource_id": "r1", "start": 0, "end": 2, "duration": 2, "frozen": true}
  ]
}
```

### Tests
- `backend/tests/test_optimizer.py`: 4 casos (base 9p, replan con retraso en etapa 2 → 12p, exclusión de recursos, capacidad inválida). `4 passed`.
- Ejecución: `cd backend && uv venv .venv && uv pip install --python .venv/bin/python pytest && .venv/bin/python -m pytest -q`.

## Contratos de datos (Fase 2)

### Predictor — `backend/core/predictor.py`
- `generate_historical_data(n_runs=500, seed=42) -> pd.DataFrame`
  - Columnas: `batch_size, resource_load, base_duration, base_waste_rate, duration_real, waste_real`.
- `StageAIEstimator(n_estimators=80, max_depth=10, random_state=42)`
  - `.fit(df)`, `.train_default(n_runs=500, seed=42)`.
  - `.predict(batch_size, resource_load, base_duration, base_waste_rate) -> StagePrediction`
  - `.predict_stage(stage, batch_size, resource_load)`.
- `StagePrediction(duration_mean, duration_std, waste_mean, waste_std)`: incertidumbre = std entre árboles del RandomForest.

### Simulador — `backend/core/simulator.py`
- `run_sensitivity_analysis(stages, resources, target_demand, n_simulations=50, seed=42, estimator=None) -> dict`
- Métricas devueltas:
  - `deadline`, `on_time_probability`, `expected_waste_rate`.
  - `bottleneck: {resource_id, name, utilization}` (mayor utilización media).
  - `deterministic: {makespan, schedule}` vs `ai_adjusted: {makespan, delta_vs_deterministic, simulated_mean, simulated_p50, simulated_p90, simulated_std, schedule}`.
  - `makespans: list[int]` para histograma/UI.

### Tests
- `backend/tests/test_ai_module.py`: 5 casos (señales de datos históricos, validación, incertidumbre del modelo, estructura y métricas Monte Carlo, parámetros inválidos). Suite completa al cierre de Fase 3: `14 passed`.


## Despliegue (Fase 5)

| Archivo | Propósito |
|---------|-----------|
| `backend/Dockerfile` | `python:3.12-slim`, usuario no-root, uvicorn `0.0.0.0:8000`, healthcheck `GET /api/default-scenario` |
| `frontend/Dockerfile` | Multi-stage `node:22-alpine` → `nginx:1.27-alpine`; build arg `VITE_API_URL=/api` |
| `frontend/nginx.conf` | Fallback SPA (`try_files`) y proxy `/api/` → `http://backend:8000/api/` |
| `docker-compose.yml` | Servicios `backend` (8000) y `frontend` (5173→80) con `depends_on: service_healthy` |
| `README.md` + `LICENSE` | Resumen ejecutivo, arquitectura, formulación LaTeX, metodología IA, guía Docker; licencia MIT |

```bash
docker compose up --build     # frontend: http://localhost:5173 · API/Swagger: http://localhost:8000/docs
```

- El proxy relativo `/api` evita CORS y URLs absolutas en producción.
- Verificación local completa: `docker compose up --build -d` (Compose v5.8.1 en `~/.docker/cli-plugins`) levanta backend y frontend en estado `healthy`; UI 200, proxy `/api` 200 y `POST /api/plan` a través de Nginx responde `makespan=65`.

## Cómo ejecutar

Backend (puerto 8000):

```bash
cd backend
uv venv .venv && uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/uvicorn api.main:app --reload --port 8000
```

Frontend (puerto 5173):

```bash
cd frontend
npm install
npm run dev
```

- API por defecto: `http://localhost:8000/api`; se puede sobreescribir con `VITE_API_URL`.
- Flujo UI: «Escenario demo» → ajustar demanda/capacidades → configurar perturbación → «Simular y replanificar» (`POST /api/plan` y después `POST /api/replan`).
- Build de producción: `npm run build` (`tsc --noEmit` + `vite build`) OK; bundle ~684 kB por Recharts (aviso de tamaño, no bloqueante).

## Frontend (Fase 4)

| Componente | Responsabilidad |
|------------|-----------------|
| `ControlPanel` | Escenario demo, demanda, capacidad por recurso, perturbación y disparo de simulación |
| `KpiCards` | Makespan antes→después, utilización máxima, cuello de botella y riesgo IA (Monte Carlo) |
| `GanttChart` | Barras horizontales (Recharts) plan inicial vs reajustado por etapa/recurso, con congeladas atenuadas |
| `UtilizationChart` | Utilización por recurso antes/después (%) |
| `api.ts` | `fetchDefaultScenario`, `postPlan`, `postReplan`; errores 400/422 y caída de conexión |

## Contratos de datos (Fase 3) — API

Arranque: `cd backend && .venv/bin/uvicorn api.main:app --reload --port 8000` · Swagger: `/docs`.
CORS: `allow_origins=["*"]` (solo desarrollo). Errores: `422` validación Pydantic, `400` regla de dominio.

| Método | Ruta | Descripción |
|--------|------|-------------|
| GET | `/api/default-scenario` | Escenario realista precargado (6 etapas, 4 recursos) |
| POST | `/api/plan` | Plan base RCPSP + Monte Carlo IA |
| POST | `/api/replan` | Before/after + deltas de makespan, utilización y cuello de botella |

### GET /api/default-scenario → 200

```json
{
 "name": "Planta de envasado de jugo citrico",
 "description": "Linea de 6 etapas con 4 recursos renovables. Demanda objetivo 500 lotes; las capacidades y mermas reflejan una operacion realista de dos turnos.",
 "target_demand": 500.0,
 "resources": [
  {
   "id": "lavadora",
   "name": "Lavadora industrial",
   "capacity_per_period": 1.0
  },
  {
   "id": "extractora",
   "name": "Extractora centrifuga",
   "capacity_per_period": 2.0
  },
  {
   "id": "pasteurizador",
   "name": "Pasteurizador HTST",
   "capacity_per_period": 1.0
  },
  {
   "id": "envasadora",
   "name": "Envasadora aseptica",
   "capacity_per_period": 1.0
  }
 ],
 "stages": [
  {
   "id": "lavado",
   "name": "Recepcion y lavado",
   "base_duration": 0.018,
   "required_resource": "lavadora",
   "base_waste_rate": 0.02,
   "previous_stage_id": null
  },
  {
   "id": "extraccion",
   "name": "Extraccion de jugo",
   "base_duration": 0.03,
   "required_resource": "extractora",
   "base_waste_rate": 0.05,
   "previous_stage_id": "lavado"
  },
  {
   "id": "filtrado",
   "name": "Filtrado y clarificado",
   "base_duration": 0.012,
   "required_resource": "extractora",
   "base_waste_rate": 0.01,
   "previous_stage_id": "extraccion"
  },
  {
   "id": "pasteurizado",
   "name": "Pasteurizacion",
   "base_duration": 0.02,
   "required_resource": "pasteurizador",
   "base_waste_rate": 0.02,
   "previous_stage_id": "filtrado"
  },
  {
   "id": "envasado",
   "name": "Envasado aseptico",
   "base_duration": 0.028,
   "required_resource": "envasadora",
   "base_waste_rate": 0.03,
   "previous_stage_id": "pasteurizado"
  },
  {
   "id": "etiquetado",
   "name": "Etiquetado y paletizado",
   "base_duration": 0.01,
   "required_resource": "envasadora",
   "base_waste_rate": 0.01,
   "previous_stage_id": "envasado"
  }
 ]
}
```

### POST /api/plan → 200

Request (ejemplo con `n_simulations=3`; por defecto 50):

```json
{
 "stages": [
  {
   "id": "lavado",
   "name": "Recepcion y lavado",
   "base_duration": 0.018,
   "required_resource": "lavadora",
   "base_waste_rate": 0.02,
   "previous_stage_id": null
  },
  {
   "id": "extraccion",
   "name": "Extraccion de jugo",
   "base_duration": 0.03,
   "required_resource": "extractora",
   "base_waste_rate": 0.05,
   "previous_stage_id": "lavado"
  },
  {
   "id": "filtrado",
   "name": "Filtrado y clarificado",
   "base_duration": 0.012,
   "required_resource": "extractora",
   "base_waste_rate": 0.01,
   "previous_stage_id": "extraccion"
  },
  {
   "id": "pasteurizado",
   "name": "Pasteurizacion",
   "base_duration": 0.02,
   "required_resource": "pasteurizador",
   "base_waste_rate": 0.02,
   "previous_stage_id": "filtrado"
  },
  {
   "id": "envasado",
   "name": "Envasado aseptico",
   "base_duration": 0.028,
   "required_resource": "envasadora",
   "base_waste_rate": 0.03,
   "previous_stage_id": "pasteurizado"
  },
  {
   "id": "etiquetado",
   "name": "Etiquetado y paletizado",
   "base_duration": 0.01,
   "required_resource": "envasadora",
   "base_waste_rate": 0.01,
   "previous_stage_id": "envasado"
  }
 ],
 "resources": [
  {
   "id": "lavadora",
   "name": "Lavadora industrial",
   "capacity_per_period": 1.0
  },
  {
   "id": "extractora",
   "name": "Extractora centrifuga",
   "capacity_per_period": 2.0
  },
  {
   "id": "pasteurizador",
   "name": "Pasteurizador HTST",
   "capacity_per_period": 1.0
  },
  {
   "id": "envasadora",
   "name": "Envasadora aseptica",
   "capacity_per_period": 1.0
  }
 ],
 "target_demand": 500.0,
 "n_simulations": 3,
 "seed": 42
}
```

Response:

```json
{
 "plan": {
  "makespan": 65,
  "target_demand": 500.0,
  "objective": 65.0,
  "feasible": true,
  "warnings": [],
  "schedule": [
   {
    "stage_id": "lavado",
    "resource_id": "lavadora",
    "start": 0,
    "end": 10,
    "duration": 10,
    "frozen": false
   },
   {
    "stage_id": "extraccion",
    "resource_id": "extractora",
    "start": 10,
    "end": 26,
    "duration": 16,
    "frozen": false
   },
   {
    "stage_id": "filtrado",
    "resource_id": "extractora",
    "start": 26,
    "end": 33,
    "duration": 7,
    "frozen": false
   },
   {
    "stage_id": "pasteurizado",
    "resource_id": "pasteurizador",
    "start": 33,
    "end": 44,
    "duration": 11,
    "frozen": false
   },
   {
    "stage_id": "envasado",
    "resource_id": "envasadora",
    "start": 44,
    "end": 59,
    "duration": 15,
    "frozen": false
   },
   {
    "stage_id": "etiquetado",
    "resource_id": "envasadora",
    "start": 59,
    "end": 65,
    "duration": 6,
    "frozen": false
   }
  ]
 },
 "sensitivity": {
  "n_simulations": 3,
  "deadline": 65,
  "on_time_probability": 0.0,
  "expected_waste_rate": 0.2595,
  "bottleneck": {
   "resource_id": "envasadora",
   "name": "Envasadora aseptica",
   "utilization": 0.3178
  },
  "deterministic": {
   "makespan": 65
  },
  "ai_adjusted": {
   "makespan": 80,
   "delta_vs_deterministic": 15,
   "simulated_mean": 92.33,
   "simulated_p50": 93.0,
   "simulated_p90": 95.4,
   "simulated_std": 4.04,
   "schedule": [
    {
     "stage_id": "lavado",
     "resource_id": "lavadora",
     "start": 0,
     "end": 12,
     "duration": 12,
     "frozen": false
    },
    {
     "stage_id": "extraccion",
     "resource_id": "extractora",
     "start": 12,
     "end": 32,
     "duration": 20,
     "frozen": false
    },
    {
     "stage_id": "filtrado",
     "resource_id": "extractora",
     "start": 32,
     "end": 40,
     "duration": 8,
     "frozen": false
    },
    {
     "stage_id": "pasteurizado",
     "resource_id": "pasteurizador",
     "start": 40,
     "end": 54,
     "duration": 14,
     "frozen": false
    },
    {
     "stage_id": "envasado",
     "resource_id": "envasadora",
     "start": 54,
     "end": 73,
     "duration": 19,
     "frozen": false
    },
    {
     "stage_id": "etiquetado",
     "resource_id": "envasadora",
     "start": 73,
     "end": 80,
     "duration": 7,
     "frozen": false
    }
   ]
  },
  "makespans": [
   93,
   96,
   88
  ]
 }
}
```

### POST /api/replan → 200

Request (`base_plan` = objeto `plan` devuelto por `/api/plan`):

```json
{
 "stages": [
  {
   "id": "lavado",
   "name": "Recepcion y lavado",
   "base_duration": 0.018,
   "required_resource": "lavadora",
   "base_waste_rate": 0.02,
   "previous_stage_id": null
  },
  {
   "id": "extraccion",
   "name": "Extraccion de jugo",
   "base_duration": 0.03,
   "required_resource": "extractora",
   "base_waste_rate": 0.05,
   "previous_stage_id": "lavado"
  },
  {
   "id": "filtrado",
   "name": "Filtrado y clarificado",
   "base_duration": 0.012,
   "required_resource": "extractora",
   "base_waste_rate": 0.01,
   "previous_stage_id": "extraccion"
  },
  {
   "id": "pasteurizado",
   "name": "Pasteurizacion",
   "base_duration": 0.02,
   "required_resource": "pasteurizador",
   "base_waste_rate": 0.02,
   "previous_stage_id": "filtrado"
  },
  {
   "id": "envasado",
   "name": "Envasado aseptico",
   "base_duration": 0.028,
   "required_resource": "envasadora",
   "base_waste_rate": 0.03,
   "previous_stage_id": "pasteurizado"
  },
  {
   "id": "etiquetado",
   "name": "Etiquetado y paletizado",
   "base_duration": 0.01,
   "required_resource": "envasadora",
   "base_waste_rate": 0.01,
   "previous_stage_id": "envasado"
  }
 ],
 "resources": [
  {
   "id": "lavadora",
   "name": "Lavadora industrial",
   "capacity_per_period": 1.0
  },
  {
   "id": "extractora",
   "name": "Extractora centrifuga",
   "capacity_per_period": 2.0
  },
  {
   "id": "pasteurizador",
   "name": "Pasteurizador HTST",
   "capacity_per_period": 1.0
  },
  {
   "id": "envasadora",
   "name": "Envasadora aseptica",
   "capacity_per_period": 1.0
  }
 ],
 "target_demand": 500.0,
 "base_plan": {
  "makespan": 65,
  "target_demand": 500.0,
  "objective": 65.0,
  "feasible": true,
  "warnings": [],
  "schedule": [
   {
    "stage_id": "lavado",
    "resource_id": "lavadora",
    "start": 0,
    "end": 10,
    "duration": 10,
    "frozen": false
   },
   {
    "stage_id": "extraccion",
    "resource_id": "extractora",
    "start": 10,
    "end": 26,
    "duration": 16,
    "frozen": false
   },
   {
    "stage_id": "filtrado",
    "resource_id": "extractora",
    "start": 26,
    "end": 33,
    "duration": 7,
    "frozen": false
   },
   {
    "stage_id": "pasteurizado",
    "resource_id": "pasteurizador",
    "start": 33,
    "end": 44,
    "duration": 11,
    "frozen": false
   },
   {
    "stage_id": "envasado",
    "resource_id": "envasadora",
    "start": 44,
    "end": 59,
    "duration": 15,
    "frozen": false
   },
   {
    "stage_id": "etiquetado",
    "resource_id": "envasadora",
    "start": 59,
    "end": 65,
    "duration": 6,
    "frozen": false
   }
  ]
 },
 "disruption": {
  "start_period": 30,
  "stage_id": "envasado",
  "delay_factor": 1.5,
  "new_resource_capacity": null
 },
 "penalty_weight": 1.0
}
```

Response:

```json
{
 "before": {
  "makespan": 65,
  "target_demand": 500.0,
  "objective": 65.0,
  "feasible": true,
  "warnings": [],
  "schedule": [
   {
    "stage_id": "lavado",
    "resource_id": "lavadora",
    "start": 0,
    "end": 10,
    "duration": 10,
    "frozen": false
   },
   {
    "stage_id": "extraccion",
    "resource_id": "extractora",
    "start": 10,
    "end": 26,
    "duration": 16,
    "frozen": false
   },
   {
    "stage_id": "filtrado",
    "resource_id": "extractora",
    "start": 26,
    "end": 33,
    "duration": 7,
    "frozen": false
   },
   {
    "stage_id": "pasteurizado",
    "resource_id": "pasteurizador",
    "start": 33,
    "end": 44,
    "duration": 11,
    "frozen": false
   },
   {
    "stage_id": "envasado",
    "resource_id": "envasadora",
    "start": 44,
    "end": 59,
    "duration": 15,
    "frozen": false
   },
   {
    "stage_id": "etiquetado",
    "resource_id": "envasadora",
    "start": 59,
    "end": 65,
    "duration": 6,
    "frozen": false
   }
  ]
 },
 "after": {
  "makespan": 77,
  "target_demand": 500.0,
  "objective": 44.0,
  "feasible": true,
  "warnings": [],
  "schedule": [
   {
    "stage_id": "lavado",
    "resource_id": "lavadora",
    "start": 0,
    "end": 10,
    "duration": 10,
    "frozen": true
   },
   {
    "stage_id": "extraccion",
    "resource_id": "extractora",
    "start": 10,
    "end": 26,
    "duration": 16,
    "frozen": true
   },
   {
    "stage_id": "filtrado",
    "resource_id": "extractora",
    "start": 30,
    "end": 37,
    "duration": 7,
    "frozen": false
   },
   {
    "stage_id": "pasteurizado",
    "resource_id": "pasteurizador",
    "start": 37,
    "end": 48,
    "duration": 11,
    "frozen": false
   },
   {
    "stage_id": "envasado",
    "resource_id": "envasadora",
    "start": 48,
    "end": 71,
    "duration": 23,
    "frozen": false
   },
   {
    "stage_id": "etiquetado",
    "resource_id": "envasadora",
    "start": 71,
    "end": 77,
    "duration": 6,
    "frozen": false
   }
  ]
 },
 "kpis": {
  "makespan_before": 65,
  "makespan_after": 77,
  "makespan_delta": 12,
  "makespan_delta_pct": 18.46,
  "utilization_before": {
   "lavadora": 0.1538,
   "extractora": 0.1769,
   "pasteurizador": 0.1692,
   "envasadora": 0.3231
  },
  "utilization_after": {
   "lavadora": 0.1299,
   "extractora": 0.1494,
   "pasteurizador": 0.1429,
   "envasadora": 0.3766
  },
  "utilization_delta": {
   "lavadora": -0.0239,
   "extractora": -0.0275,
   "pasteurizador": -0.0263,
   "envasadora": 0.0535
  },
  "bottleneck_before": "envasadora",
  "bottleneck_after": "envasadora"
 }
}
```

### Tests
- `backend/tests/test_api.py`: 5 casos (escenario, plan+sensibilidad, replan before/after+KPIs, etapa 400, demanda 422).

## Decisiones clave
- D (2026-12-13): proyecto aislado en `/mnt/datos/portafolio/ai-dynamic-planner`.
- D (2026-12-13): `core/` sin dependencias web para testabilidad y reuso (CLI, notebooks).
- D (2026-12-13): el predictor IA estima `duration_ratio = duration_real / base_duration` (RF no extrapola duraciones absolutas); duración = `base_duration * ratio`.
