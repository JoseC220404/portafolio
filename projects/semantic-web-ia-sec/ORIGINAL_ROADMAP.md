# ORIGINAL_ROADMAP — semantic-web-ia-sec

Fork con acuerdo del equipo de `Aletziz/semantic-web-videojuegos` (Web Semántica, dominio videojuegos).
## Base compartida (equipo — no se reescribe, se hereda)
- Ontología OWL de 7 entidades (`ontologia/videojuegos.owl`) + validación HermiT.
- ETL: limpieza, triplificación RDF, validación SPARQL y carga a Neo4j (`etl/fase2..fase5`).
- `pipeline/text2cypher.py`: RAG estructurado + escudo anti-alucinaciones de 4 capas.
- UI (`app/app.py`), batería de evaluación (`evaluacion/fase8_bateria.py`), demo end-to-end.

## Giro propio (identidad técnica para CV / maestría)
- Enfoque: **IA Web + Ciberseguridad** sobre el mismo grafo, no un chatbot más.
- Verificación estricta contra el grafo: EXPLAIN + validación semántica antes de ejecutar.
- Trazabilidad de subgrafo: registrar nodos/relaciones usados para justificar cada respuesta.
- Defensa NL→Cypher: detección de inyección, abuso (consultas costosas/DoS), límites y auditoría.

## Estado por fase
- [x] 1. Ontología y dominio
- [x] 2. Limpieza / normalización de datos
- [x] 3. Modelado de esquema y consultas de referencia
- [x] 4. Triplificación RDF + validación SPARQL
- [x] 5. Carga y validación cruzada en Neo4j
- [x] 6. Text2Cypher con Ollama — *config ya env-driven (`OLLAMA_URL`/`OLLAMA_MODEL`)*
- [x] 7. Interfaz web (Streamlit)
- [x] 8. Batería de evaluación
- [x] 9. Seguridad y trazabilidad *(fase propia)*: `pipeline/security_and_audit.py`
      (S1 solo lectura · S2 prompt injection · S3 Cypher injection · S4 cota/LIMIT
      · S5 evidencia de subgrafo SHA-256) + auditoría JSONL por consulta
      · credenciales `NEO4J_READ_*` separadas de `NEO4J_USER` (ETL)
      · `tests/test_original_security.py`: **17/17 OK** (LLM y Neo4j mockeados)
- [x] 10. API FastAPI *(fase propia)*: `api/server.py`
      `GET /health` (Neo4j :7474 + Ollama, nunca 5xx) · `POST /ask` (respuesta
      fundamentada, Cypher, subgrafo, auditoría, tiempos) · `GET /evaluation`
      · Pydantic (`API_MAX_PREGUNTA`) · CORS por `CORS_ORIGINS`
      · `tests/test_api_contract.py`: **13/13 OK**
      Levantar: `pip install -r requirements.txt` y
      `uvicorn api.server:app --host 127.0.0.1 --port 8000`
- [x] 11. Publicación *(fase propia)*: `README.md` (origen y aporte propio,
      Mermaid, métricas reales de `reporte_fase8.json`, límites, futuras líneas)
      + `docs/THREAT_MODEL.md` (48 líneas) + `.gitignore` endurecido
      (`.env.*`, `.env.example` permitido, `.venv/`, `__pycache__/`, caches, logs)
      · README del equipo preservado en `docs/README_EQUIPO.md`

## Pasos manuales (yo, fuera del repo)
1. Capturas de `/docs`, `/health`, `/ask` (válida y bloqueada) y Streamlit.
2. Levantar Neo4j + Ollama con `.env` local y ejecutar la demo end-to-end.
3. `git push` de la rama al fork propio; comprobar que `.env` y `logs/` no salen.
4. Grabar demo (2-3 min) y enlazarla en CV / postulación a maestría.
