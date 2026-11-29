# Arquitectura

```mermaid
flowchart LR
    U[URL del usuario] --> F[Frontend vanilla JS]
    F -->|POST /predict| API[FastAPI]
    API --> V{Validación Pydantic<br/>http/https + host}
    V -->|422| E[Error]
    V -->|ok| N[normalize_url<br/>lowercase, sin www.]
    N --> X[extract_features<br/>19 features URL-only]
    X --> M[LogisticRegression<br/>scaler + modelo]
    M --> R{Host en Tranco top 10k<br/>y no acortador/host gratuito?}
    R -->|sí| T[legitima · trusted_domain]
    R -->|no| P[veredicto del modelo]
    T --> J[PredictResponse]
    P --> J
    J --> F
```

## Capas

| Capa | Responsabilidad | Archivo |
|---|---|---|
| Presentación | Formulario, estados de carga/error, tabla de features | `frontend/` |
| API | Validación, CORS, composición del veredicto | `backend/app/main.py` |
| Normalización | Quitar `www.`, bajar a minúsculas, recortar `/` final | `backend/ml/preprocess.py` |
| Features | 19 métricas del string de la URL, sin red | `backend/ml/preprocess.py` |
| Inferencia | Vector en orden canónico → scaler → modelo | `backend/app/model.py` |
| Reputación | Tranco top 10k con exclusión de acortadores/hosts gratuitos | `backend/app/reputation.py` |

## Decisiones de diseño

- **El orden de features es un contrato.** `feature_cols.pkl` se guarda junto al modelo y al scaler; `extract_features()` devuelve las claves en ese mismo orden. Cambiarlo sin reentrenar rompería las predicciones en silencio.
- **El scaler se ajusta con `ndarray`, no con `DataFrame`.** Así no guarda nombres de columnas con prefijos (`own_`/`ds_`) que luego difieren de la inferencia.
- **Artefactos versionados.** `model.pkl`, `scaler.pkl` y `feature_cols.pkl` pesan menos de 5 KB: clonar el repo basta para ejecutar la API.
- **Datos crudos fuera del repo.** El CSV de 57 MB se descarga con `backend/data/download.py`; la caché Parquet se regenera.
- **Sin red en inferencia.** Ni WHOIS, ni DNS, ni descarga de la página: latencia predecible y sin fugas de privacidad del usuario.

## Flujo de entrenamiento

```mermaid
flowchart LR
    CSV[PhiUSIIL 235 795 URLs] --> CACHE[features_cache.parquet]
    CACHE --> SPLIT[GroupShuffleSplit por dominio]
    SPLIT --> A[A: features del dataset]
    SPLIT --> B[B: features propias]
    B --> AUG[+1 copia con path<br/>de cada legítima de train]
    AUG --> BPM[B+aug → modelo en producción]
    A --> CMP[Comparación offline]
    BPM --> CMP
    CMP --> MET[metrics.json]
```

Ver `backend/ml/train.py`, `docs/features.md`, `docs/selected_features.md` y `docs/model_card.md`.
