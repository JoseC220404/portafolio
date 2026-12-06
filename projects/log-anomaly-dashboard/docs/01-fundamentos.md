# Fase 1 · Fundamentos: anomalías en logs y Isolation Forest

> Documento de base técnica del proyecto. Define **qué** se va a detectar, **con qué
> unidad de análisis**, **por qué** Isolation Forest y **cómo** se evaluará sin
> etiquetas reales. Las fases 2–6 implementan lo aquí decidido; si una decisión
> cambia, se actualiza este documento en el mismo commit.

---

## 1. Qué es una anomalía en un log de servidor web

Un log de acceso es una secuencia de eventos `(timestamp, ip, method, path, status,
latency_ms, bytes, user_agent)`. No existe una definición universal de "anomalía":
depende del **contexto** (hora, entidad, baseline histórico) y del **coste** de
equivocarse. Por eso el proyecto no detecta "peticiones malas" sino **ventanas de
comportamiento que se desvían del patrón aprendido**.

Taxonomía operativa que el sistema debe cubrir:

| # | Patrón | Señal en el log | Ejemplo |
|---|---|---|---|
| A1 | **Volumétrico** | tasa de peticiones por IP/global muy superior al baseline | scraping, DDoS de capa 7 |
| A2 | **Ráfaga de errores** | ratio `5xx` o `4xx` elevado en una ventana | caída de la app, fuzzing de rutas |
| A3 | **Entidad rara** | IP/ASN/user-agent poco frecuentes o nuevos | bot nuevo, proxy residencial |
| A4 | **Ruta sensible** | concentración de peticiones a `/.env`, `/admin`, `/wp-login.php`, `../` | escaneo, intento de explotación |
| A5 | **Temporal** | actividad en horas atípicas para esa entidad; ruptura de periodicidad | cuenta comprometida, cron mal configurado |
| A6 | **Secuencial** | enumeración de IDs, un `UA` para miles de IPs, intervalos entre peticiones casi constantes | credential stuffing, bots |
| A7 | **Exfiltración** | muchos `200` + `bytes` altos sobre endpoints de datos | fuga de información |

**Consecuencia de diseño:** una petición aislada rara vez es anómala (un `404` es
normal). La unidad de análisis será una **ventana agregada por entidad** (§3), no
la fila individual. Esto también reduce el ruido y el coste computacional.

### Lo que el sistema *no* pretende

- No es un WAF ni sustituye reglas deterministas: un ataque conocido (`/.env`) se
  detecta mejor con una regla que con ML. El dashboard combinará ambas señales.
- No infiere intención ni atribución. Solo prioriza eventos para revisión humana.
- No aprende de etiquetas reales: en producción no las hay.

---

## 2. Enfoques de detección y por qué no se eligen

| Enfoque | Idea | Fortaleza | Limitación para este caso |
|---|---|---|---|
| Umbrales / z-score / EWMA | desviación respecto a media móvil | trivial, explicable | asume normalidad y estacionalidad simple; muchas alertas en tráfico con cola larga |
| LOF | densidad local vs vecinos | detecta anomalías **locales** | O(n²) y necesita `n_neighbors`; caro con millones de ventanas |
| One-Class SVM | frontera en espacio kernel | buen rendimiento en datasets pequeños | O(n²)–O(n³), sensible a escala y a `ν`, no escala a streaming |
| HDBSCAN | clustering de densidad | no exige fijar `k`; encuentra grupos | no produce *score* continuo ni umbral natural; clusters anómalos quedan fuera |
| Autoencoder | error de reconstrucción | captura correlaciones no lineales y secuencias | requiere muchos datos/GPU, propenso a reconstruir también anomalías, menos interpretable |
| Supervisado | clasificador con etiquetas | mejor precisión si hay etiquetas | **no hay etiquetas**; las de un dataset sintético no generalizan |
| **Isolation Forest** | aislamiento aleatorio | no supervisado, O(n log n) con submuestreo, sin supuestos de distribución, score continuo | solo separa por ejes, sufre con anomalías locales/masificadas (§4.4) |

**Decisión:** Isolation Forest como detector principal, con **baseline estadístico**
(z-score/EWMA) como comparación obligatoria en la evaluación (Fase 4). Si el
baseline empata, el proyecto lo reporta: la honestidad del resultado vale más que
una métrica inflada.

---

## 3. Unidad de análisis y features (contrato para la Fase 3)

Dos granularidades complementarias, ambas derivadas del mismo pipeline:

1. **Global (serie temporal):** una fila por ventana de 1 minuto. Detecta A1, A2 y
   caídas. Alimenta el gráfico principal del dashboard.
2. **Por entidad:** una fila por `(ip, ventana)` con suficiente tráfico (≥ 2
   peticiones; el umbral se ajustó en la Fase 3 al volumen del dataset). Detecta
   A3–A7. Alimenta el panel de alertas.

Regla anti-leakage: cada fila de la ventana `t` usa **solo** eventos de
`[t, t+w)` y se puntúa al cerrar la ventana; el historial por IP y las medias
móviles se calculan únicamente con ventanas anteriores. Nunca se usan
estadísticas del futuro ni del conjunto de test.

Features implementadas en Fase 3 (se validarán por estabilidad en Fase 4):

| Grupo | Features |
|---|---|
| Volumen | `n_requests`, `requests_per_sec`, `distinct_paths`, `distinct_user_agents` |
| Errores | `ratio_4xx`, `ratio_5xx`, `ratio_401_403`, `ratio_404` |
| Diversidad | entropía de Shannon de `path` y de `user_agent`, ratio de rutas únicas |
| Sensibilidad | `ratio_sensitive_paths`, `n_traversal`, `ratio_admin` |
| Latencia | media, p95, std de `latency_ms` |
| Cadencia | media/std del intervalo entre peticiones (bots ≈ constante) |
| Contexto | `hour_sin`, `hour_cos`, `weekday`, ratio frente a EWMA de la misma hora |
| Entidad | ventanas previas de la IP, peticiones históricas, ratio frente a su media, ASN/geo si existe |

Normalización: `RobustScaler` ajustado **solo con train** (mediana/IQR; IF no
necesita escala, pero el baseline y futuros modelos sí). La ciclicidad horaria se
codifica con seno/coseno para no romper la continuidad 23 h → 0 h.

---

## 4. Isolation Forest: mecánica y justificación

### 4.1 Cómo funciona

1. Se construyen `t` árboles. Cada uno recibe una **submuestra** aleatoria de
   tamaño `ψ` (por defecto 256) del conjunto de ventanas.
2. En cada nodo se elige una feature al azar y un punto de corte uniforme entre su
   mínimo y máximo en esa submuestra. Los puntos se dividen y se repite hasta
   aislar cada punto o alcanzar `⌈log₂ ψ⌉` de profundidad.
3. Un punto anómalo, al estar en una zona poco densa, requiere **menos cortes**
   para quedar aislado → camino `h(x)` corto.
4. Se promedia la profundidad sobre los árboles y se normaliza:

$$s(x,\psi) = 2^{-\frac{\mathbb{E}[h(x)]}{c(\psi)}},\qquad
c(n) = 2H(n-1) - \frac{2(n-1)}{n},\quad H(i)\approx \ln(i)+0.5772$$

`s ≈ 1` → anómalo; `s ≈ 0.5` → sin evidencia; `s < 0.5` → normal.

### 4.2 Por qué encaja aquí

- **Sin etiquetas.** Es el requisito real: los logs de producción no vienen
  etiquetados y las etiquetas sintéticas solo sirven para evaluar.
- **Coste.** Entrenar con `ψ = 256` es O(t·ψ log ψ): se puede reentrenar por
  ventanas sin infraestructura pesada, algo imposible con LOF/OC-SVM a escala.
- **Sin supuesto distribucional.** Los conteos de logs son de cola larga y
  multimodales; IF no asume normalidad como z-score.
- **Score continuo y ordenable.** Permite fijar el umbral por **presupuesto de
  alertas** (p. ej. top 0.5 % de ventanas/día) en lugar de por una probabilidad
  inventada. `contamination` solo mueve el umbral, no reordena los scores.
- **Explicabilidad suficiente.** La profundidad media por feature (o perturbación
  de una feature y variación del score) permite responder "¿por qué esta ventana?"
  con las 3 features que más contribuyen. No es SHAP exacto, pero es auditable.

### 4.3 Limitaciones que el proyecto debe declarar

| Limitación | Efecto | Mitigación |
|---|---|---|
| Cortes solo paralelos a los ejes | no detecta anomalías definidas por una **combinación** (p. ej. latencia normal + bytes altos) | features de ratio e interacción; comparar con autoencoder en trabajo futuro |
| Anomalías **locales** o agrupadas | un cluster anómalo denso parece normal | features por entidad + reglas deterministas; LOF como contraste |
| *Swamping* / *masking* | anomalías extremas ocultan a las moderadas | submuestreo, `max_samples` ajustado, evaluación por top-k |
| Score no calibrado | `0.7` no significa "70 % de probabilidad" | tratarlo como ranking; umbral por presupuesto de alertas |
| Deriva de concepto | el baseline cambia (nuevo despliegue, campaña) | reentrenamiento periódico + monitoreo de distribución |
| Ataques *low-and-slow* | no elevan ninguna ventana | features de tendencia multi-ventana (fuera del alcance inicial, documentado) |

### 4.4 Alternativa descartada (por ahora): autoencoder

Se justificaría si hubiera secuencias largas por entidad y datos suficientes para
aprender una representación estable. Con logs sintéticos de decenas de miles de
filas, un autoencoder sería más caro, menos reproducible y más difícil de explicar
sin aportar una ventaja medible. Queda como línea de trabajo futuro, no como
deuda oculta.

---

## 5. Evaluación sin etiquetas reales

El generador de la Fase 2 **sí** conoce qué ventanas contaminó. Esas etiquetas se
guardan en una columna separada (`is_injected_anomaly`) y se usan **solo para
evaluar**, nunca como input del modelo. El pipeline de producción no las lee.

| Métrica | Qué responde | Cómo se calcula |
|---|---|---|
| **Recall de anomalías inyectadas** | ¿detectamos lo que sabemos que metimos? | % de ventanas inyectadas con `score ≥ umbral` |
| **Precision@k** | de las `k` alertas más altas, ¿cuántas son relevantes? | inspección contra ground truth sintético |
| **Tasa de falsos positivos** | coste operativo | ventanas normales marcadas / 1 000 ventanas |
| **Latencia de detección** | ¿cuánto tarda en saltar? | ventanas entre inicio del escenario y primera alerta |
| **Estabilidad** | ¿el resultado depende de la semilla? | Jaccard del top-k entre 5 semillas y `contamination ∈ {0.01, 0.05, 0.1}` |
| **Separación** | ¿hay ranking útil? | ROC-AUC **diagnóstico** contra etiquetas sintéticas (no es métrica de despliegue) |
| **Baseline** | ¿IF aporta algo? | mismas métricas con z-score/EWMA y umbral simple |

Criterio de éxito de la Fase 4: IF debe superar al baseline en recall con una tasa
de falsos positivos comparable, y su top-20 debe ser inspeccionable y coherente con
los escenarios inyectados. Si no lo logra, se documenta y se ajusta el enfoque; no
se maquilla el resultado.

---

## 6. Decisiones fijadas para las siguientes fases

| Decisión | Valor |
|---|---|
| Esquema de log | `timestamp, ip, method, path, status, latency_ms, bytes, user_agent` (+ `is_injected_anomaly` solo en el dataset sintético) |
| Ventana | 60 s deslizante, sin solape para entrenamiento |
| Entidades | global y `(ip, ventana)` con ≥ 2 peticiones |
| Modelo | `IsolationForest(n_estimators=200, max_samples=256, contamination="auto")`, umbral por presupuesto |
| Escalado | `RobustScaler` ajustado solo con train (IF es invariante a escalado lineal; sirve para baseline y futuros modelos) |
| Split | temporal 70/15/15 (train/validación/test), nunca aleatorio |
| Artefactos | modelo, scaler y lista ordenada de features versionados; datos crudos fuera del repo |
| Evaluación | ground truth sintético solo para medir; comparación obligatoria con baseline |

## Referencias

- Liu, Ting & Zhou (2008). *Isolation Forest*. ICDM.
- Liu, Ting & Zhou (2012). *Isolation-Based Anomaly Detection*. ACM TKDD.
- Chandola, Banerjee & Kumar (2009). *Anomaly Detection: A Survey*. ACM CSUR.
- Goldstein & Uchida (2016). *A Comparative Evaluation of Unsupervised Anomaly
  Detection Algorithms for Multivariate Data*. PLoS ONE.
- scikit-learn: `sklearn.ensemble.IsolationForest` (documentación de `contamination`
  y `offset_`).
