# Informe final del proyecto

## Grafo de conocimiento de videojuegos y LLM local con Ollama

**Asignatura:** Web Semántica  
**Tipo de trabajo:** Proyecto académico  
**Integrantes:** José Carlos Fernández Gattorno, Alexis González Rodríguez, Diosvany López Acosta  
**Fecha:** diciembre de 2026  
**Repositorio:** https://github.com/Aletziz/semantic-web-videojuegos

---

## Resumen ejecutivo

El proyecto implementa un sistema de preguntas y respuestas en español sobre un conjunto de 1.500 videojuegos, combinando Web Semántica y un modelo de lenguaje local. El conocimiento se modela mediante una ontología OWL 2 verificada con HermiT, se transforma a RDF/Turtle (19.808 triples) y se carga en Neo4j. Las preguntas del usuario se traducen a consultas Cypher mediante qwen2.5-coder:3b a través de Ollama, con un escudo de validación que impide ejecutar consultas inválidas o inventadas.

Los resultados principales son:

- Ontología consistente y razonamiento verificado (clasificación de `EstudioIndie` y de `JuegoDeSaga`, propiedad inversa de precuela).
- Validación cruzada SPARQL 1.1 ↔ Cypher: 10/10 preguntas objetivo con resultados idénticos.
- Evaluación final del pipeline NL→Cypher: 97% de precisión estricta sobre 30 corridas (meta: >90%).
- Batería adversarial: 5/5 comportamientos esperados.
- Interfaz web interactiva con Streamlit y visualización del grafo con Pyvis.

---

## 1. Introducción y objetivos

Los modelos de lenguaje pequeños tienden a inventar respuestas factuales. El proyecto parte de la hipótesis de que el problema no se resuelve pidiendo al modelo que sea cuidadoso, sino cambiando su función: el LLM traduce la pregunta natural a una consulta verificable sobre una base de conocimiento formal y el sistema valida la consulta antes de ejecutarla. La respuesta se obtiene siempre del grafo, lo que elimina estructuralmente las alucinaciones.

**Objetivo general:** diseñar e implementar un sistema QA basado en ontología OWL y Neo4j que responda preguntas en español sobre 1.500 videojuegos y sus entidades asociadas.

**Preguntas objetivo (CQs):**

| # | Pregunta | Entidades |
|---|---|---|
| CQ1 | ¿Qué juegos RPG fueron desarrollados por FromSoftware tras 2015? | Videojuego, Género, Desarrollador |
| CQ2 | ¿En qué plataformas está disponible 'The Witcher 3'? | Videojuego, Plataforma |
| CQ3 | ¿Qué personajes pertenecen a la saga 'Final Fantasy' y en qué juegos aparecen? | Personaje, Saga, Videojuego |
| CQ4 | ¿Qué publicadores han distribuido juegos desarrollados por 'Nintendo EPD'? | Publicador, Videojuego, Desarrollador |
| CQ5 | ¿Cuáles son los 5 mejores juegos en Metacritic del género Estrategia? | Videojuego, Género |
| CQ6 | ¿Qué juegos son secuelas directas dentro de la saga 'Dark Souls'? | Videojuego, Saga |
| CQ7 | ¿En qué año se lanzó el primer juego de la saga 'Super Mario'? | Videojuego, Saga |
| CQ8 | ¿Qué desarrolladores crearon juegos disponibles en PC y Nintendo Switch? | Desarrollador, Plataforma |
| CQ9 | ¿Qué juegos comparten género Aventura y cuentan con el personaje Link? | Videojuego, Personaje |
| CQ10 | ¿Qué plataformas soportan videojuegos de estudios Indie? | Plataforma, Género |

---

## 2. Metodología y fases

El proyecto se organizó en ocho fases con entregables verificables:

1. **Definición del dominio y propuesta:** entidades, CQs y arquitectura.
2. **Ingesta y limpieza (ETL):** dataset público VGChartz 2016 (16.719 filas, 11.562 juegos únicos); selección de 1.500 juegos con metadato completo, normalización de géneros y plataformas, agregación de ports (un juego = un nodo), detección de sagas y secuelas, y enriquecimiento curado y documentado.
3. **Ontología OWL 2:** generación con Owlready2 y verificación en Protégé con HermiT.
4. **Triplificación RDF y validación SPARQL:** conversión de los CSV procesados a Turtle y fusión con la ontología.
5. **Carga en Neo4j:** carga idempotente por lotes, constraints únicos y materialización de la inferencia `:EstudioIndie`.
6. **Pipeline Text-to-Cypher:** LLM local vía Ollama, few-shot, lint sintáctico/topológico/de fidelidad, `EXPLAIN` con reintento y entity linking.
7. **Interfaz web:** chatbot en Streamlit con visualización del subgrafo resultante en Pyvis.
8. **Evaluación:** batería de 10 CQs × 3 corridas, métricas de precisión y latencia, y batería adversarial.

Cada fase se validó automáticamente antes de avanzar (razonador, consultas SPARQL de control y conteos en Neo4j), lo que permitió detectar defectos en su fase.

---

## 3. Arquitectura del sistema

```text
vgchartz 2016 (Kaggle)
    │  Fase 2 · ETL con pandas (normalización, 3 tiers, enriquecimiento curado)
    ▼
data/processed/*.csv ──► Fase 4 · triplificación rdflib ──► videojuegos_datos.ttl
    │                                   + ontología OWL 2 (Fase 3)     │
    │                                                                 ▼
    │                    grafo_completo.ttl ──► HermiT: CONSISTENTE
    │                                                                 │
    │  Fase 5 · carga Neo4j (constraints, :EstudioIndie)              ▼
    ▼                                                           Neo4j :7474
Streamlit :8501 ◄── respuesta NL determinista ◄── filas Cypher ◄──┘
    ▲                                  ▲
    │  Fase 6 · pipeline text2cypher   │  escudo de 9 capas + reintentos
    └──── pregunta NL ──► Ollama (3B) ─┘  entity linking + FUERA_DE_ALCANCE
```

Todo el stack se ejecuta localmente: ontología y grafo en disco, Neo4j como servicio local, Ollama con el modelo en memoria e interfaz web en el puerto 8501. Ninguna respuesta depende de servicios externos.

---

## 4. Modelado semántico: ontología OWL 2

La ontología (`ontologia/videojuegos.owl`) define 10 clases, 19 datatype properties y 8 object properties. Además de las siete clases del dominio (Videojuego, Genero, Desarrollador, Publicador, Plataforma, Personaje y Saga), incorpora tres decisiones de diseño:

- **`Empresa`** como superclase de `Desarrollador` y `Publicador`, ya que una misma compañía puede actuar en ambos roles. La disjunción se declara a nivel de grupo (`AllDisjoint(Videojuego, Genero, Plataforma, Personaje, Saga, Empresa)`).
- **`EstudioIndie ≡ Desarrollador ∧ (esIndependiente = true)`**, clase definida que permite al razonador clasificar automáticamente los estudios independientes (CQ10).
- **`JuegoDeSaga ≡ Videojuego ∧ parteDeSaga some Saga`** y la propiedad inversa `esPrecuelaDe ≡ inverseOf(esSecuelaDe)`.

Se declaran además `desarrolladoPor exactly 1`, existenciales de género y plataforma para `Videojuego`, y `esSecuelaDe` irreflexiva y asimétrica.

La verificación con HermiT 1.4.x en Protégé confirmó que la ontología es consistente; se comprobaron la clasificación inferida de `ThatGameCompany` como `EstudioIndie` y de los juegos de Dark Souls como `JuegoDeSaga`, la inferencia de la inversa `esPrecuelaDe`, y una inconsistencia controlada introduciendo manualmente `Journey` como `EstudioIndie` para verificar que el razonador explica el conflicto. Las capturas están en `docs/capturas/`.

---

## 5. Datos, RDF, SPARQL y Neo4j

- **ETL:** selección de 1.500 juegos; 12 géneros, 24 plataformas, 430 desarrolladores, 78 publicadores, 20 sagas, 17 personajes, 139 apariciones y 142 relaciones de secuela. Todo el enriquecimiento y las normalizaciones están declarados en `etl/fase2_limpieza.py` y en `data/processed/reporte_fase2.json`.
- **Grafo RDF:** 19.808 triples en `data/rdf/videojuegos_datos.ttl`, sin colisiones de slug, con IRIs unificados entre los individuos de demostración de la ontología y el grafo masivo. El grafo combinado (`grafo_completo.ttl`) es consistente bajo HermiT.
- **Validación SPARQL:** las diez CQs se tradujeron a SPARQL 1.1 y se compararon con los resultados verificados del ETL: 10/10 exactas.
- **Carga en Neo4j:** 7 constraints únicos, carga por lotes con `UNWIND` y conteos verificados al 100% frente a los CSV. La inferencia de HermiT se materializa como label `:Desarrollador:EstudioIndie`.
- **Validación cruzada SPARQL ↔ Cypher:** 10/10 conjuntos de resultados idénticos fila a fila. En CQ10 se consulta por el axioma en SPARQL (`esIndependiente = true`) y por el label materializado en Cypher (`:EstudioIndie`), mostrando equivalencia semántica entre ambos paradigmas.

---

## 6. Pipeline NL→Cypher y escudo anti-alucinaciones

`pipeline/text2cypher.py` envía a qwen2.5-coder:3b (Ollama, temperatura 0) un prompt de sistema con el esquema del grafo y ejemplos few-shot orientados a patrones de consulta. La consulta generada atraviesa un escudo de validación de nueve capas:

1. Few-shot estricto.
2. Lint sintáctico (rechaza sintaxis MongoDB/SQL y otros errores).
3. Lint topológico (relaciones imposibles entre labels).
4. Lint bidireccional (detecta flechas invertidas que devolverían cero filas).
5. Ligadura de variables (resuelve el label heredado de variables sin etiqueta).
6. Lint de fidelidad (rechaza literales inventados que no aparecen en la pregunta).
7. Lint de cobertura (evita consultas que eliminan filtros de la pregunta).
8. `EXPLAIN` contra Neo4j con reintento y retroalimentación del error (temperatura 0→0.4).
9. Entity linking con jerarquía de confianza para paráfrasis del usuario.

Cuando la pregunta queda fuera del esquema, el sistema devuelve una negativa honesta (`FUERA_DE_ALCANCE`) con la lista de lo que sí puede responder, en lugar de forzar una respuesta inventada.

---

## 7. Interfaz web y evaluación

La interfaz (`app/app.py`) usa Streamlit y Pyvis: muestra el estado de Neo4j y Ollama, responde la pregunta con la consulta Cypher generada y dibuja el subgrafo de vecindad de las entidades devueltas.

La evaluación (`evaluacion/fase8_bateria.py`, resultados en `evaluacion/reporte_fase8.json`) se ejecutó con 3 corridas por pregunta (30 corridas totales):

| Métrica | Resultado |
|---|---|
| Precisión global estricta | 97% (29/30) |
| CQ2–CQ10 | 100% |
| CQ1 | 67% (fallo residual: filtro por regex sobre el título en una corrida) |
| Batería adversarial | 5/5 comportamientos esperados |
| Corridas con escudo activo | 4/30 |
| Corridas con entity linking | 3/30 |
| Latencia media LLM (CPU) | 8,4 s |
| Latencia media Neo4j | 6 ms |
| Latencia end-to-end | ≈8,5 s (meta <3 s no alcanzada en CPU) |

La evolución de la precisión durante el desarrollo fue 40% → 77% → 63% → 97%; la caída intermedia refleja que las nuevas capas del escudo detectaron fallos que antes pasaban inadvertidos.

---

## 8. Limitaciones y trabajo futuro

1. **Cobertura temporal del dataset:** el corte es de diciembre de 2016; no incluye Nintendo Switch ni juegos posteriores. La CQ8 se adaptó a PC y Wii U y la CQ4 original se evalúa en la batería adversarial porque el dataset registra "Nintendo" y no "Nintendo EPD".
2. **Enriquecimiento curado:** personajes y sagas no son exhaustivos; 17 personajes y 20 sagas cubren las CQs y la prueba de usabilidad.
3. **Fallo residual del 3B:** el 3% de error se debe a un filtro por expresión regular sobre el título en CQ1; queda como trabajo futuro la validación semántica de intención.
4. **Latencia en CPU:** no se alcanzó la meta de 3 s; se mitigó con `keep_alive` y few-shot compacto. Trabajo futuro: GPU, modelos más pequeños o límite de tokens.
5. **Mantenimiento de la documentación:** la memoria técnica (`docs/memoria.md`) incluye capturas embebidas en base64 que aumentan su tamaño; pueden migrarse a enlaces relativos a `docs/capturas/`.

---

## 9. Conclusiones

1. La hipótesis del RAG estructurado se confirmó: un pipeline de traducción con validación permite que un modelo de 3B parámetros en CPU alcance 97% de precisión sobre un grafo de conocimiento propio, sin respuestas alucinadas en la evaluación final.
2. La ontología OWL guió el ETL, HermiT verificó el conocimiento completo y las clases definidas aportaron inferencia utilizable (`EstudioIndie`, precuelas).
3. La validación cruzada SPARQL ↔ Cypher (10/10) garantiza que ambas representaciones del conocimiento son equivalentes.
4. La iteración guiada por evidencia fue decisiva: cada batería fallida se convirtió en una capa del escudo o en un ejemplo few-shot.
5. Una negativa honesta es una respuesta de calidad: explicar lo que el sistema sí puede responder evita que la interfaz mienta.

---

## 10. Referencias

1. W3C. (2012). *OWL 2 Web Ontology Language Document Overview*.
2. W3C. (2013). *SPARQL 1.1 Query Language Recommendation*.
3. Neo4j. (2024). *Cypher Query Language Developer Guide*.
4. Ollama. (2024). *Local Inference with Small Language Models*.
5. Lamy, J.-B. owlready2. *Ontology-oriented programming in Python with automatic classification and high level constructs for biomedical ontologies*. Artificial Intelligence in Medicine.
6. rdflib contributors. *rdflib — A Python library for working with RDF*.
7. Streamlit Inc. *Streamlit — A faster way to build and share data apps*.
8. Pyvis contributors. *pyvis — visualize interactive network graphs*.
9. Kaggle. *Video Games Sales as at 22 Dec 2016 (vgchartz)*.

---

## Anexo: reproducción y artefactos

Artefactos principales del repositorio:

| Artefacto | Ruta |
|---|---|
| Ontología OWL 2 y generador | `ontologia/videojuegos.owl`, `ontologia/construir_ontologia.py` |
| ETL y validaciones | `etl/fase2_limpieza.py`, `etl/fase4_*.py`, `etl/fase5_*.py` |
| Grafos RDF | `data/rdf/videojuegos_datos.ttl`, `grafo_completo.ttl`, `grafo_completo.nt` |
| Pipeline NL→Cypher | `pipeline/text2cypher.py`, `pipeline/demo_end2end.py` |
| Interfaz web | `app/app.py` |
| Evaluación | `evaluacion/fase8_bateria.py`, `evaluacion/reporte_fase8.json` |
| Memoria técnica | `docs/memoria.md` |
| Guía de Protégé | `docs/guia_protege.md` |
| Capturas | `docs/capturas/` |

Pasos de ejecución: instalar dependencias con `pip install -r requirements.txt`, copiar `.env.example` a `.env` y configurar credenciales de Neo4j (API HTTP en `:7474`) y Ollama; después ejecutar las fases en el orden indicado en el `README.md`.

---

**Repositorio del proyecto:** https://github.com/Aletziz/semantic-web-videojuegos
