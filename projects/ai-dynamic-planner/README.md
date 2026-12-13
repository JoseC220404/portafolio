# AI Dynamic Planner

**Planificador y replanificador dinámico de procesos con optimización combinatoria e IA predictiva.**

Un sistema full-stack que construye un cronograma óptimo bajo recursos limitados (RCPSP), estima la incertidumbre de ejecución con *machine learning* y **replanifica en tiempo real** cuando ocurre una disrupción (retrasos, pérdida de capacidad o cambios de demanda), congelando la parte del plan ya ejecutada.

> Demo: línea de envasado de jugo cítrico, 6 etapas y 4 recursos. Plan determinista de 65 periodos → plan reajustado de 77 periodos (+18.46 %) tras un retraso del 50 % en el envasado; la simulación Monte Carlo identifica la envasadora como cuello de botella (≈33 % de utilización media).

---

## Resumen ejecutivo

La planificación de procesos industriales rara vez falla por falta de un cronograma inicial, sino por la **fragilidad del cronograma frente a eventos**: una etapa se retrasa, un recurso pierde capacidad o la demanda cambia. Este proyecto aborda ese problema en tres capas:

1. **Optimización:** un motor RCPSP (Resource-Constrained Project Scheduling Problem) con precedencias y recursos renovables genera el plan base minimizando el *makespan*.
2. **IA predictiva:** un ensamble de Random Forests estima duración y merma por etapa a partir del tamaño de lote y la carga del recurso, devolviendo también una banda de incertidumbre.
3. **Replanificación:** ante una disrupción, el motor congela las tareas ya ejecutadas y reoptimiza el resto minimizando el retraso acumulado y la penalización por exceder el plazo original.

El resultado es una aplicación reproducible, contenerizada y con tests, que combina **investigación de operaciones + aprendizaje automático + ingeniería de software**.

### Resultados de la demo (semilla 42, 50 simulaciones)

| Métrica | Valor |
|---|---|
| Makespan determinista | 65 periodos |
| Makespan ajustado por IA (carga nominal) | 80 periodos |
| Makespan simulado (media / p50 / p90) | 85.2 / 85.5 / 99.1 periodos |
| Probabilidad de cumplir el plazo determinista | 0 % (el plan base ignora la carga real) |
| Merma esperada | 26.1 % |
| Cuello de botella | Envasadora (33.5 % utilización media) |
| Replanificación (retraso etapa «envasado», factor 1.5, t₀ = 30) | 65 → 77 periodos (+18.46 %) |

La probabilidad de cumplimiento del 0 % es un hallazgo, no un fallo: evidencia que un plan determinista **subestima sistemáticamente** el efecto de la carga. El análisis Monte Carlo cuantifica ese sesgo y permite dimensionar buffers con criterio.

---

## Arquitectura

```
┌──────────────────────────┐        HTTP/JSON       ┌───────────────────────────┐
│ Frontend                 │  GET  /api/default-…   │ FastAPI (backend/api)     │
│ React 19 + TS + Vite 7   │  POST /api/plan        │ Pydantic v2 + CORS        │
│ Tailwind 4 + Recharts    │  POST /api/replan      │ Validación y serialización│
└─────────────┬────────────┘ ◀──────────────────────└─────────────┬─────────────┘
              │                                                   │
              │ Nginx (Docker)                                    │ imports
              │ proxy /api → backend:8000                         ▼
              │                                     ┌───────────────────────────┐
              └────────────────────────────────────▶│ core/ (dominio puro)      │
                                                    │ models · optimizer        │
                                                    │ predictor · simulator     │
                                                    └───────────────────────────┘
```

- **`backend/core/`** — lógica pura sin dependencias web: dataclasses, SSGS-RCPSP, RandomForest y Monte Carlo. Reutilizable desde CLI o notebooks.
- **`backend/api/`** — capa delgada: esquemas Pydantic, endpoints y traducción de errores de dominio a HTTP 400.
- **`frontend/`** — dashboard con panel de control, KPIs comparativos y Gantt inicial vs reajustado.

### Stack

| Capa | Tecnologías |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic v2, NumPy, Pandas, scikit-learn, SciPy |
| Frontend | React 19, TypeScript, Vite 7, Tailwind CSS 4, Recharts |
| Infra | Docker multi-stage, Nginx, Docker Compose |
| Calidad | pytest (14 tests), `tsc --noEmit`, build reproducible |

---

## Formulación matemática

### Conjuntos

- \(\mathcal{S}\): etapas del proceso, \(|\mathcal{S}| = n\).
- \(\mathcal{R}\): recursos renovables.
- \(\mathcal{T} = \{0,1,\dots,T\}\): horizonte discreto.
- \(\pi(i)\): predecesora inmediata de la etapa \(i\) (cadena de proceso).
- \(\mathcal{F} \subseteq \mathcal{S}\): etapas **congeladas** (ya ejecutadas antes de la disrupción).
- \(\mathcal{N} = \mathcal{S} \setminus \mathcal{F}\): etapas a reoptimizar.

### Parámetros

| Símbolo | Descripción |
|---|---|
| \(p_i\) | duración base por unidad de la etapa \(i\) |
| \(w_i \in [0,1)\) | tasa de merma base |
| \(r(i) \in \mathcal{R}\) | recurso requerido por la etapa \(i\) |
| \(C_r\) | capacidad del recurso \(r\) por periodo |
| \(D\) | demanda objetivo |
| \(t_0\) | periodo de inicio de la disrupción |
| \(\delta\) | factor de retraso aplicado a la etapa afectada |
| \(s_i^{b}, e_i^{b}\) | inicio y fin del plan base |
| \(\lambda \ge 0\) | peso de la penalización por exceder el makespan base |

### Duraciones efectivas

Cada etapa procesa más unidades de las demandadas por la merma (rework):

\[
d_i = \left\lceil \frac{p_i \, D}{1 - w_i} \right\rceil
\]

Tras la disrupción, la etapa afectada \(i^{*}\) se expande:

\[
d_i' = \begin{cases}
\left\lceil \delta \, d_i \right\rceil, & i = i^{*} \\
d_i, & i \ne i^{*}
\end{cases}
\]

y la capacidad del recurso puede degradarse a \(C_r' \le C_r\).

### Conjunto congelado

\[
\mathcal{F} = \{\, i \in \mathcal{S} \mid e_i^{b} \le t_0 \,\}
\]

Las etapas de \(\mathcal{F}\) mantienen exactamente su horario original y su ocupación de recursos.

### Variables de decisión

\[
s_i \in \mathbb{Z}_{\ge 0}, \quad e_i = s_i + d_i', \quad \forall i \in \mathcal{N}
\]

\[
C_{\max} = \max_{i \in \mathcal{S}} e_i
\]

### Restricciones del replanificador

**Precedencia:**

\[
s_i \ge e_{\pi(i)} \quad \forall i \in \mathcal{S}, \; \pi(i) \ne \varnothing
\]

**No reejecutar el pasado** (las tareas no congeladas no pueden empezar antes de la disrupción):

\[
s_i \ge t_0 \quad \forall i \in \mathcal{N}
\]

**Capacidad de recursos renovables** (uso unitario por etapa activa):

\[
\sum_{\substack{i \in \mathcal{N} \\ r(i)=r \\ s_i \le t < e_i}} 1
\;+\;
\sum_{\substack{j \in \mathcal{F} \\ r(j)=r \\ \hat{s}_j \le t < \hat{e}_j}} 1
\;\le\; C_r'
\quad \forall r \in \mathcal{R}, \; \forall t \in \mathcal{T}
\]

**Horarios congelados:**

\[
s_i = \hat{s}_i, \quad e_i = \hat{e}_i \quad \forall i \in \mathcal{F}
\]

### Función objetivo

El plan base minimiza el makespan:

\[
\min \; C_{\max}
\]

El replanificador minimiza el retraso de las tareas no ejecutadas más una penalización por exceder el plazo original:

\[
\min_{s_i} \; \sum_{i \in \mathcal{N}} \max\!\left(0,\; e_i - e_i^{b}\right)
\;+\;
\lambda \, \max\!\left(0,\; C_{\max} - C_{\max}^{b}\right)
\]

con \(C_{\max}^{b}\) el makespan del plan base. \(\lambda = 1\) por defecto.

### Complejidad y solución

RCPSP es **NP-hard** (generaliza job-shop scheduling). El motor implementa un **Serial Schedule Generation Scheme (SSGS)** con tres reglas de prioridad topológicas (orden base, duración descendente y *start* base) y conserva la solución de menor objetivo. Para cadenas de proceso seriales, el esquema es exacto; para redes generales es una heurística determinista y reproducible.

---

## Metodología de IA

### 1. Datos históricos sintéticos

`generate_historical_data(n_runs=500, seed=42)` simula ejecuciones con:

- lote \(B \sim U(10, 200)\),
- carga del recurso \(\ell \sim U(0.35, 1.5)\),
- duración base \(p \sim U(0.5, 6)\) y merma \(w \sim U(0.01, 0.15)\).

La duración observada crece de forma sublineal con el lote y se degrada con la sobrecarga:

\[
d_{\text{real}} = p \cdot \left(\frac{B}{100}\right)^{0.18}
\cdot \left(1 + 0.65(\ell-1)^+ + 0.08\,\ell\right) \cdot \varepsilon,
\qquad \varepsilon \sim \text{LogN}(0, 0.07)
\]

\[
w_{\text{real}} = \mathrm{clip}\!\left(
w + 0.06(\ell-1)^+ + 0.012\frac{B}{100} + \eta,\; 0.001,\; 0.6
\right),
\qquad \eta \sim \mathcal{N}(0, 0.01)
\]

La interfaz `StageAIEstimator.fit(df)` permite sustituir estos datos sintéticos por históricos reales de un MES sin tocar la API.

### 2. Modelo predictivo

Dos `RandomForestRegressor` (80 árboles, profundidad 10, semilla 42):

- **Duración:** se predice el **ratio** \(\rho = d_{\text{real}} / p\), no la duración absoluta. Esta decisión evita que el bosque tenga que extrapolar en \(B\), ya que los árboles no extrapolan fuera del rango de entrenamiento. La duración final es
  \[
  \hat{d}_i = p_i \cdot \hat{\rho}(B, \ell).
  \]
- **Merma:** se predice \(w\) con características \((B, \ell, w_{\text{base}})\), acotada a \([0, 0.95]\).

**Incertidumbre:** la desviación estándar entre las predicciones de los árboles,

\[
\hat{\sigma}(x) = \sqrt{\frac{1}{K-1}\sum_{k=1}^{K}\left(f_k(x) - \bar{f}(x)\right)^2},
\]

aproxima la dispersión epistémica del ensamble sin supuestos distribucionales adicionales.

### 3. Análisis de sensibilidad (Monte Carlo)

`run_sensitivity_analysis(..., n_simulations=50)` ejecuta:

1. Muestreo por simulación de \(B \sim D\cdot\text{LogN}(0, 0.12^2)\) y \(\ell \sim \mathrm{clip}(\mathcal{N}(1, 0.18^2), 0.3, 1.6)\).
2. Predicción de \(\hat{d}_i\) y \(\hat{w}_i\) por etapa con el modelo IA.
3. Reoptimización con SSGS para cada escenario.
4. Agregación de métricas:
   - \(\widehat{P}(\text{a tiempo}) = \frac{1}{M}\sum_{m=1}^{M}\mathbf{1}[C_{\max}^{(m)} \le C_{\max}^{b}]\),
   - cuello de botella: \(\arg\max_r \frac{1}{M}\sum_m \frac{\text{uso}_r^{(m)}}{C_{\max}^{(m)} C_r}\),
   - percentiles p50/p90 del makespan y merma esperada \(1 - \prod_i (1 - \hat{w}_i)\),
   - comparativa plan determinista vs plan ajustado con carga nominal.

Todo el proceso es determinista para una semilla dada, lo que hace los resultados reproducibles en papers y evaluaciones.

---

## API

| Método | Ruta | Descripción |
|---|---|---|
| `GET` | `/api/default-scenario` | Escenario realista precargado (6 etapas, 4 recursos) |
| `POST` | `/api/plan` | Plan base RCPSP + análisis Monte Carlo |
| `POST` | `/api/replan` | Plan antes/después + delta de makespan, utilización y cuello de botella |
| `GET` | `/docs` | Swagger UI autogenerado |

Errores: `422` validación Pydantic; `400` regla de dominio (p. ej., capacidad < 1 o etapa inexistente).

---

## Inicio rápido con Docker

Requisito: Docker con el plugin Compose.

```bash
git clone <repo-url> ai-dynamic-planner
cd ai-dynamic-planner
docker compose up --build
```

- Dashboard: **http://localhost:5173**
- API + Swagger: **http://localhost:8000/docs**

El frontend se compila con `VITE_API_URL=/api` y Nginx proxya `/api` hacia el backend, por lo que no hay CORS ni URLs absolutas en producción.

Detener: `docker compose down` (añade `-v` para limpiar volúmenes si se añaden en el futuro).

### Desarrollo local (sin Docker)

```bash
# Backend (terminal 1)
cd backend
uv venv .venv && uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/uvicorn api.main:app --reload --port 8000

# Frontend (terminal 2)
cd frontend
npm install
npm run dev
```

Variables de entorno: `VITE_API_URL` (por defecto `http://localhost:8000/api`).

### Tests

```bash
cd backend
.venv/bin/python -m pytest -q        # 14 passed
cd ../frontend
npm run build                        # tsc --noEmit + vite build
```

---

## Estructura del repositorio

```
ai-dynamic-planner/
├── docker-compose.yml
├── README.md
├── PROJECT_STATE.md
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── core/          # models · optimizer · predictor · simulator
│   ├── api/           # schemas · main
│   └── tests/         # 14 tests
└── frontend/
    ├── Dockerfile
    ├── nginx.conf
    └── src/           # App · api · types · components
```

---

## Relevancia para maestría y portafolio

- **Rigor formal:** problema NP-hard formulado con conjuntos, restricciones y objetivo explícitos; heurística justificada y evaluada.
- **IA con incertidumbre:** predicción con bandas de confianza, simulación Monte Carlo y métricas de riesgo accionables (probabilidad de cumplimiento, p90).
- **Ingeniería de software:** separación dominio/API/UI, tipado estricto, tests, reproducibilidad por semilla y despliegue en un comando.
- **Extensibilidad:** el motor admite más etapas y recursos, capacidades no unitarias y datos históricos reales; la interfaz `StageAIEstimator` desacopla el modelo del resto del sistema.

## Hoja de ruta

- [ ] Persistencia de escenarios y planes (SQLModel + PostgreSQL).
- [ ] Replanificación en streaming con eventos de planta (Kafka/WebSocket).
- [ ] Comparativa con solver exacto (OR-Tools CP-SAT) en instancias pequeñas.
- [ ] Reentrenamiento del predictor con datos reales y validación temporal.
- [ ] Autenticación y multi-tenant.

## Licencia

MIT — ver [`LICENSE`](LICENSE).
