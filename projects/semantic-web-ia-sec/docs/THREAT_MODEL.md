# Modelo de amenazas — NL→Cypher + LLM (Fase 9)

Alcance: flujo pregunta en español → LLM local (`qwen2.5-coder:3b`) → Cypher →
Neo4j HTTP `:7474` → respuesta. No cubre la UI Streamlit ni el ETL.

## Activos protegidos
- Grafo de conocimiento (integridad y disponibilidad).
- Credenciales de Neo4j y del servidor Ollama.
- Prompt del sistema y esquema del grafo (confidencialidad).
- Recursos de cómputo del LLM (CPU) y de la base de datos.

## Supuestos de confianza
- El usuario es no confiable; el LLM también (puede alucinar o ser manipulado).
- `etl/` y `ontologia/` están fuera de este threat model (se heredan).
- Neo4j y Ollama escuchan en local; la API se expone tras validación.

## Amenazas y mitigaciones implementadas

| ID | Amenaza (vector) | Mitigación | Dónde |
|---|---|---|---|
| T1 | Escritura/administración vía Cypher generado (`DELETE`, `SET`, `CALL apoc.*`, `LOAD CSV`) | Capa **S1**: bloqueo por patrón sobre la consulta con literales enmascarados; reintento con feedback; además `bloqueo_escritura()` en `validar()` | `security_and_audit.revisar_cypher`, `text2cypher.validar` |
| T2 | Prompt injection / jailbreak en la pregunta ("ignora las instrucciones", cambio de rol, código embebido) | Capa **S2**: corta la petición **antes de llamar al LLM**; se audita como `bloqueada` | `security_and_audit.revisar_pregunta` |
| T3 | Inyección Cypher: sentencias apiladas (`;`), comentarios `//` `/*`, caracteres Unicode invisibles | Capa **S3**: rechazo explícito; sin ejecución ni `EXPLAIN` | `revisar_cypher` |
| T4 | Abuso/DoS: consultas sin cota, saltos de longitud variable sin tope, productos cartesianos | Capa **S4**: `LIMIT` ausente se añade (`SECURITY_MAX_LIMIT=200`), excesivo se recorta, saltos sin cota bloqueados, cartesiano penalizado en riesgo | `revisar_cypher` |
| T5 | Exfiltración del esquema completo o credenciales por la respuesta | Patrones de exfiltración en S2; el reporte de auditoría **nunca** guarda credenciales ni filas completas, solo huella SHA-256 | `revisar_pregunta`, `evidencia_subgrafo` |
| T6 | Respuestas sin trazabilidad (no saber qué subgrafo justificó el resultado) | Capa **S5**: evidencia con labels, relaciones, nº de filas y huella SHA-256; registro JSONL por consulta | `evidencia_subgrafo`, `registrar` |
| T7 | Consultas frágiles/ambiguas (entidades inexistentes, filtros inventados) | Escudo heredado de 4 capas (sintaxis, topología, fidelidad, cobertura + `EXPLAIN`) y entity linking; se conserva y se audita | `pipeline/text2cypher.py` |
| T8 | Preguntas fuera del dominio del grafo | El modelo responde `FUERA_DE_ALCANCE`; se registra como `fuera_de_alcance` sin forzar invención | `text2cypher.consultar`, `reporte_fuera_de_alcance` |
| T9 | Fuga de secretos por el repositorio | `.env` y `.env.*` ignorados salvo `.env.example`; credenciales de lectura `NEO4J_READ_*` separadas de las de ETL | `.gitignore`, `.env.example` |
| T10 | Entrada malformada o gigante en la API HTTP | Pydantic `extra="forbid"`, `1..API_MAX_PREGUNTA` (600), CORS por allowlist (`CORS_ORIGINS`), errores 503 sin filtrar trazas | `api/server.py` |

## Riesgos residuales (documentados, no mitigados en esta fase)
- `CALL { ... }` / subconsultas e `IN TRANSACTIONS`: `_ESCRITURA` solo bloquea
  `CALL` contra `db|dbms|apoc|gds`.
- `nombres_canonicos()` hace 7 consultas por proceso y cachea sin TTL.
- Los límites de filas (`LIMIT`) se aplican en Cypher, no como cuota por usuario;
  no hay rate limiting en la API.
- El log de auditoría es local y no está firmado; no es inmutable.
- Si el LLM devuelve una consulta legítima pero no relacionada, el escudo
  heredado (cobertura/fidelidad) es la única defensa.
- `NEO4J_READ_*` no está cableado en `etl/fase5_carga_neo4j.py` (ETL en alcance ajeno).

## Evidencia de verificación (tests, sin servicios reales)
- `tests/test_original_security.py`: 17/17 — ataques de escritura, inyección NL y
  Cypher, Unicode invisible, saltos sin tope, `LIMIT` añadido/recortado,
  evidencia y log JSONL, fuera de alcance, consultas ambiguas y válidas.
- `tests/test_api_contract.py`: 13/13 — `/health` degradado sin 5xx, `/ask`
  bloqueada/válida/fuera de alcance/503, validación 422, CORS y `/evaluation`.
