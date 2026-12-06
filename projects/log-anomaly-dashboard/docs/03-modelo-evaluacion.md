# Fase 4 · Modelo no supervisado y evaluación

Implementa `Isolation Forest` por nivel (`entity` y `global`), umbral por
presupuesto de alertas, baseline EWMA obligatorio, estabilidad, latencia y
explicabilidad mínima. Las etiquetas sintéticas se usan **solo para medir**; ni
el modelo ni el umbral las leen.

Artefactos generados:

| Archivo | Contenido |
|---|---|
| `backend/ml/artifacts/{entity,global}_iforest.joblib` | modelo + `RobustScaler` + contrato de features (≈0,5 MB) |
| `backend/ml/artifacts/{entity,global}_metadata.json` | features, umbral, presupuesto, bounds y parámetros |
| `backend/ml/artifacts/{entity,global}_evaluation.json` | métricas, estabilidad, latencia, top-20 y barrido |
| `backend/ml/artifacts/phase4_report.json` | resumen de ambos niveles |

```bash
cd backend
.venv/bin/python -m ml.train            # entrena entity + global
.venv/bin/python -m ml.train --level entity --budget 0.03
```

## Modelo y score

```python
IsolationForest(
    n_estimators=200,
    max_samples=256,
    contamination="auto",   # solo fija offset_; no se usa para alertar
    random_state=42,
)
```

- Se ajusta **solo con `X_train`** (matriz ya escalada con mediana/IQR de train).
- `score = -score_samples(X)`; mayor ⇒ más anómalo. No es una probabilidad.
- `contamination` no reordena `score_samples`; por eso el umbral se decide por
  presupuesto y el ranking es invariante a ese parámetro.

### Umbral por presupuesto

```python
threshold = np.quantile(train_scores, 1 - budget)   # budget = 0.005 por defecto
```

El operador elige cuántas alertas puede revisar, no una probabilidad inventada.
El umbral se calibra en train y se aplica a val/test. Las métricas de despliegue
son ranking (`precision@k`) y alertas/día; ROC-AUC queda como diagnóstico.

## Baseline EWMA

Para cada IP se calcula media y desviación EWMA (`span=60`) de `n_requests` y
`ratio_5xx` con `shift(1)`; el score es el máximo z-score (tope 10). La ventana
evaluada nunca entra en su propia media. Se compara con **el mismo presupuesto**
de alertas sobre los scores de train. Se probaron variantes de `span`
(20/60/120) y `clip` (5/10/20): el ROC-AUC por entidad se queda en 0,54–0,57,
así que la conclusión no depende de una mala elección de hiperparámetros.

## Evaluación (dataset por defecto)

Split temporal de Fase 3: entidad train/val/test 4 571/549/515 (7 anomalías en
test); global 6 988/1 479/1 476 (7 anomalías en test).

### Presupuesto 0,5 % (umbral estático de train)

| Nivel | Modelo | Alertas test | Recall | FPR/1 000 | ROC-AUC | P@10 |
|---|---|---:|---:|---:|---:|---:|
| entity | IF | 0 | 0,00 | 0,0 | **1,000** | **0,70** |
| entity | EWMA | 5 | 0,00 | 9,8 | 0,549 | 0,00 |
| global | IF | 0 | 0,00 | 0,0 | 0,927 | 0,00 |
| global | EWMA | 8 | 0,00 | 5,4 | 0,942 | 0,00 |

**Lectura honesta:** el ranking de IF por entidad es perfecto en test
(ROC-AUC 1,0; las 7 anomalías están entre las 10 primeras), pero el umbral
estático de 0,5 % no dispara ninguna alerta. La causa es la prevalencia: el
periodo de train contiene 5 escenarios (6,9 % de ventanas anómalas) y el de test
solo uno sutil (1,4 %). El cuantil de train queda por encima de los scores de
test. Es un problema de **transferencia del umbral**, no de ranking.

### Barrido de presupuesto (umbral siempre calibrado en train)

Entidad, test:

| Budget | Umbral | Alertas IF | Recall IF | Precision IF | Alertas EWMA | Recall EWMA |
|---:|---:|---:|---:|---:|---:|---:|
| 0,005 | 0,6625 | 0 | 0,00 | 0,00 | 5 | 0,00 |
| 0,010 | 0,6487 | 0 | 0,00 | 0,00 | 5 | 0,00 |
| 0,020 | 0,6284 | 3 | 0,43 | 1,00 | 7 | 0,00 |
| 0,030 | 0,5919 | 8 | **1,00** | **0,875** | 12 | 0,00 |
| 0,050 | 0,5508 | 17 | 1,00 | 0,41 | 19 | 0,00 |

En entidad, EWMA no recupera ninguna anomalía en ningún presupuesto
(ROC-AUC 0,55), mientras IF las ordena todas arriba. En global, EWMA es
competitivo (ROC-AUC 0,942 vs 0,927): se conserva como señal complementaria,
sobre todo para `credential_stuffing`, que el modelo por entidad solo detecta
parcialmente.

> El punto de 3 % se observó **después** de evaluar; sirve para cuantificar la
> transferencia, no como hiperparámetro validado. El presupuesto final debe
> elegirse por capacidad operativa y, preferiblemente, con umbral adaptativo
> (ventana móvil o top-k diario), no por el test.

### Estabilidad

Jaccard del top-50 en test entre 5 semillas del modelo:

| Nivel | Media | Mín | Máx |
|---|---:|---:|---:|
| entity | 0,761 | 0,724 | 0,818 |
| global | 0,780 | 0,754 | 0,818 |

El ranking es razonablemente estable; las diferencias se concentran en la cola
del top-50. Los conjuntos de alerta a distintos presupuestos son anidados por
construcción (mismo ranking, distinto corte).

### Latencia de detección (entidad, budget 3 %)

| Escenario | Primera alerta | Recall del escenario |
|---|---:|---:|
| `traffic_spike` | 0 min | 0,81 |
| `error_burst_5xx` | 0 min | 0,98 |
| `path_scan` | 0 min | 1,00 |
| `credential_stuffing` | 5 min | 0,01 |
| `data_exfiltration` | 0 min | 1,00 |
| `id_enumeration` | 0 min | 1,00 |

`credential_stuffing` es el caso débil por entidad: cada una de las 40 IPs hace
pocas peticiones y el ataque se ve mejor agregado (global lo detecta con recall
1,00). Es la justificación de mantener los dos niveles.

### Explicabilidad

Para cada ventana se resetea una feature a la mediana de train y se mide la caída
del score:

```python
from ml import load_artifact, feature_contributions

model = load_artifact("ml/artifacts/entity_iforest.joblib")
contributions = feature_contributions(model, raw_row, top_n=3)
# [{'feature': 'ip_rate_ratio', 'contribution': 0.044, ...}, ...]
```

Top-5 de test (todas `id_enumeration`): las features que más empujan son
`ip_rate_ratio`, `requests_per_sec`, `path_entropy` y `distinct_paths`, coherente
con una IP que acelera y diversifica rutas. El top-20 completo queda en
`*_evaluation.json` con `injected_kinds` para inspección.

## Limitaciones declaradas

- **Transferencia del umbral:** la prevalencia de anomalías cambia entre train y
  test; un cuantil estático de train es conservador. Fase 5 adopta **top-k
  diario** (ver abajo) y deja el umbral estático como señal secundaria.
- **Pocas anomalías en val/test (6–7):** las métricas de generalización son
  indicativas; no se ajustan hiperparámetros contra ellas.
- **Ground truth sintético:** valida el pipeline, no el rendimiento en logs reales.
- **Deriva de concepto:** reentrenamiento periódico y monitoreo de distribución.
- **Anomalías locales/masificadas:** IF separa por ejes; combinaciones sutiles
  pueden quedar fuera. Los ratios e interacciones de Fase 3 lo mitigan, no lo
  eliminan.

## Decisión de Fase 5: top-k diario

Se adopta un presupuesto operativo de **10 alertas/día por nivel** (configurable
con `ALERTS_PER_DAY`). Para cada día natural se ordenan las ventanas por score y
se marcan las `k` mejores. Ventajas:

- el volumen de alertas es predecible y revisable;
- absorbe la deriva de prevalencia que dejaba el umbral estático sin alertas;
- el ranking subyacente sigue siendo el de Isolation Forest, sin reentrenar.

Coste asumido: el top-k diario es una decisión retrospectiva del día (usa el
ranking de ese día, no solo el pasado). Se documenta como presupuesto de revisión,
no como detección estrictamente causal en streaming. El umbral estático de train
se sigue exponiendo en la API como `static_alert`.

## Tests

`54 passed`: determinismo del modelo, umbral monotónico y calibrado, artefacto
cargable, ausencia de etiquetas en `X`, métricas en rango, baseline sin fuga,
estabilidad, latencia y explicabilidad.
