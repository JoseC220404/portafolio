# Semantic Web · IA + Ciberseguridad

Grafo de conocimiento de videojuegos (OWL 2 → RDF/SPARQL → Neo4j) consultado en
lenguaje natural con un LLM local **verificado contra el grafo**, endurecido
frente a inyección/abuso y con **auditoría trazable** por consulta. API FastAPI
propia; UI Streamlit heredada intacta.

## Origen y Aporte Propio

Origen: fork con acuerdo del equipo de [Aletziz/semantic-web-videojuegos](https://github.com/Aletziz/semantic-web-videojuegos). Este proyecto es **autónomo** (código, ontología, datos procesados y tests viven aquí); el repo original solo se cita como atribución. Fork propio: [JoseC220404/semantic-web-videojuegos](https://github.com/JoseC220404/semantic-web-videojuegos). La memoria
del equipo original se conserva en `docs/README_EQUIPO.md`.

| Base compartida (equipo) | Transformación / aporte propio |
|---|---|
| Ontología OWL 2 (7 entidades), validación HermiT (`ontologia/`) | Diseño del modelo de amenazas NL→Cypher (`docs/THREAT_MODEL.md`) |
| ETL: limpieza, triplificación RDF, SPARQL, carga Neo4j (`etl/`) | Módulo `pipeline/security_and_audit.py` (capas S1–S5 + auditoría JSONL) |
| Text2Cypher + escudo anti-alucinaciones de 4 capas (`pipeline/text2cypher.py`) | Integración de seguridad en el pipeline y `ORIGINAL_ROADMAP.md` |
| UI Streamlit (`app/app.py`), evaluación Fase 8, demo end-to-end | API FastAPI `api/server.py` (`/health`, `/ask`, `/evaluation`) |
| — | Tests propios: `tests/test_original_security.py` (17), `tests/test_api_contract.py` (13) |
| — | Configuración por entorno (`OLLAMA_URL`, `OLLAMA_MODEL`, `NEO4J_READ_*`) y `logs/` ignorado |

## Arquitectura

```mermaid
flowchart LR
  CSV[VGChartz CSV] --> ETL[ETL: limpieza + triplificación]
  OWL[OWL 2: videojuegos.owl] --> HER[Validación HermiT]
  HER --> ETL
  ETL --> RDF[RDF + validación SPARQL]
  RDF --> NEO[(Neo4j HTTP :7474)]
  P[Pregunta NL en español] --> SEC
  NEO --> SEC[Capa de Seguridad y Auditoría<br/>S1 lectura · S2 injection NL<br/>S3 injection Cypher · S4 LIMIT/coste]
  NL[Ollama qwen2.5-coder:3b<br/>NL→Cypher + reintentos] --> SEC
  SEC --> EXEC[EXPLAIN + solo lectura<br/>LIMIT forzado]
  EXEC --> SUB[Subgrafo + huella SHA-256]
  SUB --> API[FastAPI api/server.py]
  SUB --> UI[Streamlit app/app.py]
  API --> OUT[Respuesta fundamentada<br/>Cypher · auditoría · tiempos]
```

## Resultados de evaluación (reales)

Fuente: `evaluacion/reporte_fase8.json` (modelo `qwen2.5-coder:3b`, 3 corridas
por pregunta de competencia, verdad de referencia = consultas Cypher directas).

| Métrica | Valor |
|---|---|
| Precisión global (estricta = laxa) | **96,7 %** — 29 de 30 corridas |
| CQ2–CQ10 | **100 %** (27/27 corridas) |
| CQ1 | 66,7 % (2/3): 1 corrida falla; el escudo topológico bloqueó 4 intentos y la pregunta agotó 5 reintentos con 37,98 s de LLM |
| Adversariales | **5/5 OK** (p. ej. "dark souls 2" → *Dark Souls II* por entity linking) |
| Corridas con escudo activado | 4 |
| Corridas con entity linking | 3 |
| Latencia media LLM (CPU) | 8,36 s |
| Latencia media Neo4j HTTP | 6,11 ms |

Lectura honesta: el cuello de botella es el LLM en CPU, no la base de datos; y
el único fallo es un caso de relación imposible que el escudo cortó bien pero
que el modelo de 3B no supo reformular.

## Ciberseguridad y Fiabilidad en IA

Modelo de amenazas, activos, vectores y mitigaciones: **`docs/THREAT_MODEL.md`**.

- **S1 solo lectura**: bloquea CREATE/MERGE/DELETE/SET/REMOVE/DROP/LOAD CSV/
  CALL apoc|db|dbms|gds (con literales enmascarados para evitar falsos positivos).
- **S2 prompt injection**: corta en la pregunta, antes de llamar al LLM.
- **S3 Cypher injection**: `;` apilado, comentarios `//` `/*`, Unicode invisible.
- **S4 cota y coste**: `LIMIT` forzado/recortado (`SECURITY_MAX_LIMIT`),
  saltos `*` sin tope y productos cartesianos.
- **S5 trazabilidad**: huella SHA-256 del subgrafo (labels, relaciones, filas);
  log JSONL en `logs/audit.jsonl` sin credenciales ni filas completas.
- **Credenciales**: `NEO4J_READ_*` (pipeline) separadas de `NEO4J_USER` (ETL).
- **Tests**: `tests/test_original_security.py` 17/17 y `tests/test_api_contract.py`
  13/13 (LLM y Neo4j mockeados; suite total 30/30 con `python3 -m unittest discover -s tests -p 'test_*.py'`).

## Cómo ejecutar

```bash
pip install -r requirements.txt
cp .env.example .env          # rellenar credenciales (nunca se sube .env)
uvicorn api.server:app --host 127.0.0.1 --port 8000   # API
streamlit run app/app.py                              # UI heredada
```

## Limitaciones reales

- Dataset con corte **diciembre 2016**: no hay lanzamientos posteriores.
- LLM de 3B en **CPU**: ~8,4 s de media por consulta; no es una latencia de producción GPU.
- Parte del grafo usa **enriquecimiento curado** por el equipo (Metacritic, ESRB, sagas), no solo CSV.
- En este entorno de desarrollo no hay Neo4j/Ollama levantados: los tests validan
  contrato, seguridad y forma de la respuesta, no la calidad en vivo.
- `NEO4J_READ_*` está documentado en `.env.example`, pero el cableado de credenciales
  de solo lectura en `etl/fase5_carga_neo4j.py` queda fuera del alcance de este fork.

## Líneas futuras (maestría)

- Defensa en profundidad en Neo4j: usuario con rol solo-lectura y *timeouts* de transacción.
- Detección semántica de inyección con un clasificador/embeddings, no solo reglas.
- Trazabilidad de subgrafo como grafo de procedencia (RDF/PROV) y evaluación de fidelidad.
- Modelos mayores/cuantizados en GPU y comparativa de precisión vs latencia.
- Hardening de subconsultas `CALL { ... }` e `IN TRANSACTIONS`.
