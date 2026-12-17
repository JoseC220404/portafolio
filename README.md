<img src="docs/assets/banner.svg" alt="Portafolio de proyectos de ingeniería" width="100%">

# Portafolio · JoseC220404

[![CI](https://github.com/JoseC220404/portafolio/actions/workflows/ci.yml/badge.svg)](https://github.com/JoseC220404/portafolio/actions/workflows/ci.yml)
![Projects](https://img.shields.io/badge/projects-5-3b82f6)
![Tests](https://img.shields.io/badge/tests-206-22c55e)
![License](https://img.shields.io/badge/license-MIT-green)

Repositorio único para mis proyectos: cada carpeta dentro de [`projects/`](projects/) es
autónoma, tiene su propio README, pruebas y documentación. Pensado para crecer:
los próximos trabajos se añaden aquí, sin crear un repo nuevo por cada demo.

**[Ver la página del portafolio](https://josec220404.github.io/portafolio/)** ·
[Perfil de GitHub](https://github.com/JoseC220404)

## Proyectos

| Proyecto | Descripción | Stack | Enlaces |
|---|---|---|---|
| **Phishing Detector** | Clasificación de URLs con ML interpretable, capa de reputación y análisis de fugas de datos en el dataset. | Python · FastAPI · scikit-learn · JS | [README](projects/phishing-detector/README.md) · [Model card](projects/phishing-detector/docs/model_card.md) · [Demo local](projects/phishing-detector/frontend/index.html) |
| **Password Auditor** | Auditor de fortaleza 100 % local: entropía ajustada por patrones, modelo de 3-gramas y desglose explicable. Sin red ni persistencia. | JavaScript · Node · CSP | [README](projects/password-auditor/README.md) · [Seguridad](projects/password-auditor/docs/05-seguridad.md) · [Demo](https://josec220404.github.io/portafolio/projects/password-auditor/frontend/) |
| **Log Anomaly Dashboard** | Detección no supervisada de anomalías en logs web con Isolation Forest, alertas top-k diarias y explicación por feature. | Python · FastAPI · scikit-learn · React · Chart.js | [README](projects/log-anomaly-dashboard/README.md) · [Modelo](projects/log-anomaly-dashboard/docs/03-modelo-evaluacion.md) · [Demo local](projects/log-anomaly-dashboard/frontend) |
| **AI Dynamic Planner** | Planificador RCPSP con IA predictiva y replanificación ante disrupciones (tareas congeladas), Monte Carlo, Gantt comparativo y Docker. | Python · FastAPI · scikit-learn · React · Docker | [README](projects/ai-dynamic-planner/README.md) · [Estado](projects/ai-dynamic-planner/PROJECT_STATE.md) |
| **Semantic Web IA + Ciberseguridad** | Grafo de conocimiento de videojuegos (OWL 2 → RDF/SPARQL → Neo4j) consultado en NL con LLM local verificado contra el grafo: escudo S1–S5 anti-inyección/abuso, auditoría JSONL, evidencia de subgrafo SHA-256 y API FastAPI. 96,7 % de precisión en 30 corridas (5/5 adversariales). | Python · FastAPI · Neo4j · OWL/SPARQL · Ollama | [README](projects/semantic-web-ia-sec/README.md) · [Threat model](projects/semantic-web-ia-sec/docs/THREAT_MODEL.md) · [Roadmap](projects/semantic-web-ia-sec/ORIGINAL_ROADMAP.md) |

## Qué se puede esperar de estos proyectos

- **Evaluación honesta:** splits por grupo, análisis de fugas y pruebas fuera de
  la distribución del dataset, no solo una métrica bonita.
- **Código ejecutable:** artefactos versionados, dependencias fijadas,
  `requirements-dev.txt` y comandos de reinstall/reentrenamiento documentados.
- **Calidad:** tests automatizados (206 entre los cinco proyectos), CI en GitHub
  Actions y decisiones técnicas explicadas en `docs/`.
- **Interfaz cuidada:** demos sin frameworks, accesibles y con la salida
  explicada, para que cualquier revisor pueda verificar el resultado.

## Estructura

```text
portafolio/
├── docs/                       # sitio estático de GitHub Pages
├── projects/
│   ├── README.md               # cómo añadir un proyecto nuevo
│   ├── phishing-detector/      # proyecto 01
│   │   ├── backend/
│   │   ├── frontend/
│   │   ├── docs/
│   │   └── tests/
│   ├── password-auditor/       # proyecto 02
│   │   ├── frontend/
│   │   ├── src/
│   │   ├── docs/
│   │   └── tests/
│   ├── log-anomaly-dashboard/  # proyecto 03
│   │   ├── backend/
│   │   ├── frontend/
│   │   ├── docs/
│   │   └── tests/
│   ├── semantic-web-ia-sec/    # proyecto 05
│   │   ├── api/                # FastAPI (/health /ask /evaluation)
│   │   ├── pipeline/           # NL→Cypher + seguridad/auditoría
│   │   ├── tests/
│   │   └── docs/
├── .github/workflows/ci.yml
└── README.md
```

## Añadir un proyecto nuevo

Copiar la estructura de [`projects/README.md`](projects/README.md), crear
`projects/<nombre>/` con README, tests y dependencias, y añadir una fila a la
tabla de arriba y una tarjeta en `docs/index.html`. La CI ejecuta los tests
de todos los proyectos.

## Licencia

El código está bajo [MIT](LICENSE). Los datasets tienen sus propias condiciones,
indicadas en el README de cada proyecto.
