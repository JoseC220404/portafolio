# Phishing Detector

[![CI](https://github.com/JoseC220404/portafolio/actions/workflows/ci.yml/badge.svg)](https://github.com/JoseC220404/portafolio/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.143-009485?logo=fastapi&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-1.9-F7931E?logo=scikitlearn&logoColor=white)
![Tests](https://img.shields.io/badge/tests-51%20passed-22c55e)

Detector de URLs de phishing con **Machine Learning interpretable**: 19 features
extraídas solo del texto de la URL, regresión logística y una capa de reputación
que hace auditable cada decisión. Backend en FastAPI y frontend sin frameworks.

> Parte del [portafolio](https://github.com/JoseC220404/portafolio).
> **Model card y análisis de sesgos:** [`docs/model_card.md`](docs/model_card.md).

![Demo del frontend con un dominio de confianza](docs/assets/demo.png)

## Qué hace

- Extrae 19 features de una URL sin acceder a la red (sin WHOIS, DNS ni HTML).
- Predice `phishing` / `legitima` y devuelve la confianza y las features usadas.
- Aplica una capa de reputación: dominios del **Tranco top 10k** se marcan como
  `legitima` con `reason="trusted_domain"`, pero la respuesta conserva el
  veredicto original del modelo. Acortadores y hosts gratuitos quedan excluidos.
- Valida la entrada (422 si no es `http/https` con host) y expone CORS configurable.

## Resultados

Split por dominio (0 dominios compartidos entre train y test), 46 721 URLs de test:

| Modelo | Exactitud | Precisión | Recall | F1 | ROC-AUC |
|---|---:|---:|---:|---:|---:|
| A — features del dataset (referencia) | 0.9967 | 0.9996 | 0.9926 | 0.9961 | 0.9986 |
| B — features propias | 0.9705 | 0.9729 | 0.9571 | 0.9649 | 0.9877 |
| **B+aug — producción** | **0.9468** | **0.9708** | **0.9015** | **0.9349** | **0.9725** |
| A+B — 38 features (offline) | 0.9968 | 0.9996 | 0.9927 | 0.9962 | 0.9984 |

Las referencias A y A+B usan columnas que solo existen en el dataset (no en
producción). B+aug rinde algo menos en ese split porque el dataset tiene un
sesgo fuerte: ver siguiente sección.

### Hallazgos del testing

Al probar el proyecto aparecieron dos fugas de datos que inflaban las métricas:

| Problema | Evidencia | Corrección |
|---|---|---|
| El `www.` filtraba la etiqueta | 100 % de legítimos lo tenían; solo 41 % de phishing | `normalize_url()` lo elimina antes de extraer features |
| Toda URL con path parecía phishing | 0 % de legítimos tenían path; 60 % de phishing sí | Augmentación de legítimos con paths en train + capa de reputación |

Antes: `amazon.com` y `github.com` se clasificaban como phishing con ~100 % de
confianza y **0/300** sitios populares con ruta pasaban. Después: el pipeline
acierta 300/300 en ese grupo (todos son dominios Tranco) y 0.909 en el
conjunto de estrés.

Otros arreglos: artefactos del modelo excluidos por `.gitignore`, scaler con
nombres de columnas incompatibles, sin validación de URL, README vacío y cero tests.

## Quickstart

```bash
cd projects/phishing-detector/backend
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload                          # http://127.0.0.1:8000/docs
```

En otra terminal:

```bash
cd projects/phishing-detector/frontend
python -m http.server 5500                            # http://127.0.0.1:5500
```

El frontend apunta a `http://127.0.0.1:8000/predict`. Para servirlo desde otro
origen, define `window.PHISHING_API_URL = "https://tu-api/predict"` antes de
cargar `script.js`.

```bash
curl -X POST http://127.0.0.1:8000/predict \
  -H 'Content-Type: application/json' \
  -d '{"url":"https://github.com/torvalds"}'
```

```json
{
  "url": "https://github.com/torvalds",
  "prediction": "legitima",
  "confidence": 1.0,
  "reason": "trusted_domain",
  "model_prediction": "legitima",
  "model_confidence": 0.9590,
  "features": { "...": "..." }
}
```

### Reentrenar

El CSV (57 MB) no está en el repo:

```bash
cd backend
python data/download.py       # idempotente
python ml/train.py            # reescribe ml/*.pkl y ml/metrics.json
python ml/evaluate.py         # evalúa URLs reales fuera del dataset
```

## Tests

```bash
cd backend
python -m pytest tests -q      # 51 tests: preprocess, modelo, reputación y API
```

La CI de GitHub ejecuta lo mismo en cada push.

## Estructura

```text
phishing-detector/
├── backend/
│   ├── app/                 # FastAPI: main, schemas, model, utils, reputation
│   │   └── data/            # trusted_domains.txt (Tranco top 10k)
│   ├── data/                # dataset y caché (ignorados) + download.py
│   ├── ml/                  # preprocess, train, evaluate, *.pkl, metrics.json
│   ├── tests/               # pytest
│   └── requirements*.txt
├── docs/                    # arquitectura, features, model card
└── frontend/                # index.html, style.css, script.js, favicon.svg
```

## Limitaciones

Las probabilidades no están calibradas, no se detecta phishing en dominios
legítimos comprometidos ni en acortadores, y no se analiza contenido de página.
Detalles y consecuencias en [`docs/model_card.md`](docs/model_card.md).

## Créditos y licencia

- Dataset: [PhiUSIIL Phishing URL Dataset, UCI](https://archive.ics.uci.edu/dataset/967/phiusiil+phishing+url+dataset).
- Lista de dominios: [Tranco](https://tranco-list.eu/) top 1M (se usa el top 10k).
- Licencia del código: MIT. Ver [`LICENSE`](../../LICENSE).
