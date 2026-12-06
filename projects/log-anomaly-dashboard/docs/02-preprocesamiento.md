# Fase 3 · Preprocesamiento y features por ventana

Convierte los logs crudos en dos matrices numéricas —servicio global y
entidad— con split temporal, escalado sin fuga y trazabilidad al `request_id`.

## Niveles de análisis

| Nivel | Granularidad | Filas (dataset 7 d) | Uso |
|---|---|---:|---|
| `entity` | `(minuto, ip)` con ≥ 2 peticiones | 5 635 | escaneos, fuerza bruta, enumeración, exfiltración |
| `global` | minuto observado | 9 943 | picos, ráfagas 4xx/5xx, caídas de servicio |

El umbral de 2 peticiones (en vez de 5) responde al volumen del dataset: con
~22 req/min globales, exigir 5 dejaría solo 176 ventanas, casi todas anómalas y
sin base normal para entrenar. Con 2 se conservan 5 308 ventanas normales y las
327 anómalas; las ventanas de una sola petición quedan cubiertas por el nivel
global y por las features de historial.

## Features

### Entidad (28)

| Grupo | Columnas |
|---|---|
| Volumen | `n_requests`, `requests_per_sec`, `distinct_paths`, `path_diversity`, `distinct_user_agents` |
| Errores | `ratio_4xx`, `ratio_5xx`, `ratio_401_403`, `ratio_404`, `ratio_post` |
| Sensibilidad | `ratio_sensitive`, `ratio_traversal`, `ratio_admin` |
| Latencia/tamaño | `latency_mean`, `latency_p95`, `latency_std`, `bytes_mean` |
| Diversidad | `path_entropy`, `ua_entropy` |
| Cadencia | `inter_arrival_mean`, `inter_arrival_std` (bots ≈ constante) |
| Contexto | `hour_sin`, `hour_cos`, `weekday`, `is_weekend` |
| Historial | `ip_prior_windows`, `ip_prior_requests`, `ip_rate_ratio` |

### Global (24)

Mismas features de volumen, error, latencia, entropía y contexto, sustituyendo
el historial por entidad por `distinct_ips` y `burst_ratio` (peticiones de la
ventana / EWMA de las ventanas anteriores).

Las rutas sensibles se agrupan con una regex (`\.env`, `wp-login`, `phpmyadmin`,
`etc/passwd`, `/admin`, …). No se crea una feature por ruta concreta: así el
modelo no memoriza strings y generaliza ante variantes nuevas.

## Reglas anti-leakage

1. **Ventana cerrada.** Una fila solo agrega eventos de `[window_start,
   window_end)`; se puntúa al cerrar el minuto.
2. **Historial pasado.** `ip_prior_windows` y `ip_prior_requests` son
   `cumcount`/`cumsum` desplazados: la ventana actual no se cuenta.
3. **Baseline pasado.** `burst_ratio` usa una EWMA con `shift(1)`; nunca la
   ventana que se está evaluando.
4. **Split temporal.** train < val < test por `window_start`; nunca aleatorio.
5. **Escalado solo con train.** `RobustScaler` se ajusta con train y transforma
   val/test; hay un test que perturba test y verifica que el escalador no cambia.
6. **Etiquetas fuera de la matriz.** `is_anomalous`, `injected_events` e
   `injected_kinds` viven en `EVAL_COLUMNS`; `prepare_dataset` rechaza usarlas
   como features.

## Trazabilidad

Cada `WindowedSet.links` mapea `window_id → request_id` para todas las filas
agregadas. Desde una alerta se puede recuperar la petición exacta:

```python
window_id = "20260106T102000|192.0.2.125"
ids = entity.links.query("window_id == @window_id")["request_id"]
dataset.logs[dataset.logs["request_id"].isin(ids)]
```

## Uso

```python
from loggen import generate_dataset
from ml import build_entity_windows, prepare_dataset

data = generate_dataset()
entity = build_entity_windows(data.logs)
prep = prepare_dataset(entity.features)

prep.sizes          # {'train': 4571, 'val': 549, 'test': 515}
prep.X_train.shape  # (4571, 28), escalado con mediana/IQR de train
```

Las etiquetas de test quedan en `prep.y_test` solo para medir en la Fase 4.

## Limitaciones declaradas

- **Cobertura de entidad:** el modelo por IP ve 14 349 de 90 351 peticiones
  (16 %); el resto son ventanas de un solo request, cubiertas por el nivel
  global. Es una consecuencia del tráfico sintético, no un fallo silencioso.
- **Ventanas observadas, no rejilla densa:** los minutos sin tráfico no generan
  fila; el dashboard debe dibujar huecos, no inventar ceros.
- **`latency_p95` con 2 peticiones** es la media de ambas; se mantiene por
  comparabilidad, pero aporta poco en ventanas mínimas.
- **Ground truth sintético:** sirve para validar el pipeline; no demuestra
  generalización a logs reales.

Ver [`docs/01-fundamentos.md`](01-fundamentos.md) para la justificación del
modelo y de la unidad de análisis.
