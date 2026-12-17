# MEMORIA TÉCNICA — ESQUELETO (Fase 8)

> Plantilla de redacción. Cada sección indica **qué escribir** y **qué
> evidencia adjuntar** (rutas de archivos y capturas). Los marcadores
> `[RESULTADO]` se rellenan con `evaluacion/reporte_fase8.json`.

---

## 0. Portada y resumen ejecutivo

- Título: *Grafo de Conocimiento de Videojuegos y LLM Local con Ollama*
- Stack: Protégé/HermiT · rdflib/SPARQL 1.1 · Neo4j/Cypher · Ollama
  (qwen2.5-coder:3b, CPU) · Streamlit/Pyvis
- Cifras destacadas para el resumen:
  - 1.500 juegos · 7 entidades · ~19.800 triples RDF · consistente bajo HermiT
  - Validación cruzada SPARQL↔Cypher: **10/10 CQs idénticas**
  - Precisión del pipeline NL→Cypher: **97% estricta y laxa (30 corridas,
    meta >90% superada)** · batería adversarial **5/5**
  - Latencia LLM media: **8.4s** en CPU (análisis en §7)

## 1. Introducción y objetivos (seguimiento del documento)

- Problema: alucinaciones de LLM en QA → **RAG Estructurado**: el LLM traduce
  NL→Cypher; la respuesta sale del grafo, nunca del modelo
- Los 10 CQs como hilo conductor del proyecto (copiar tabla del documento)

## 2. Arquitectura del sistema (con diagrama)

```
RAWG/Kaggle (vgchartz 2016)
   │  Fase 2: ETL pandas (normalización, tiers, enriquecimiento curado)
   ▼
data/processed/*.csv  ──►  Fase 4: triplificación rdflib ──►  videojuegos_datos.ttl
   │                                      + ontología .owl (Fase 3)   │
   │                                                                   ▼
   │                              grafo_completo.ttl ──► HermiT: CONSISTENTE
   │                                                                   │
   │  Fase 5: carga Neo4j (constraints, :EstudioIndie materializado)    ▼
   ▼                                                           Neo4j (:7474)
Streamlit (:8501) ◄── respuesta NL determinista ◄── filas Cypher ◄──┘
   ▲                                   ▲
   │  Fase 6: pipeline text2cypher     │ escudo de 9 capas + reintentos
   └──── pregunta NL ──► Ollama (3B) ──┘ + entity linking + FUERA_DE_ALCANCE
```

- Evidencia: `etl/` (5 fases), `ontologia/`, `pipeline/`, `app/`, `evaluacion/`

## 3. Modelado semántico OWL 2 (25% de la nota)

- 10 clases (7 del documento + `Empresa` + 2 definidas), 19 datatype
  properties, 8 object properties (+`esPrecuelaDe` inversa)
- **Decisiones de diseño con narrativa** (esto es lo que diferencia):
  1. `Empresa ⊑ Thing` con `Desarrollador/ Publicador ⊑ Empresa` —
     descubierto porque *Nintendo* es ambos roles en vgchartz: la disjunción
     a nivel grupo evita la inconsistencia. *Evidencia: el debugging
     documentado en el historial de la Fase 4.*
  2. `EstudioIndie ≡ Desarrollador ∧ esIndependiente=true` — HermiT clasifica
     los 5 estudios sin declararlos a mano (captura Protégé 3)
  3. `esPrecuelaDe ≡ inverseOf(esSecuelaDe)` — HermiT infiere precuelas
     (captura Protégé 4)
  4. IRI unificados demo↔bulk — la lección "Bandai Namco" del debugging:
     los individuos demo deben usar los nombres canónicos del ETL o el
     merge rompe las propiedades funcionales
- **Capturas Protégé** (5): consistencia, axioma, clasificación inferida,
  inversa inferida, inconsistencia provocada con Journey explicada
- Evidencia: `ontologia/construir_ontologia.py`, `videojuegos.owl`

## 4. Calidad de datos y Neo4j (20%)

- ETL con decisiones EXPLÍCITAS: agregación multiplataforma (1 juego=1 nodo),
  3 tiers de selección (ventas + landmarks históricos + indies), géneros
  canónicos en español, alias de desarrolladores ("From Software"→
  "FromSoftware"), ESRB K-A→E
- Limitaciones documentadas desde el día 1:
  - CQ4 'Nintendo EPD' → dato real 'Nintendo' (resuelto por entity linking)
  - CQ8 'Nintendo Switch' → dataset corta en dic-2016 (adaptada a Wii U)
  - Personajes/sagas: derivación por patrones + enriquecimiento curado
- Carga Neo4j: constraints únicos, conteos verificados 100%,
  `:EstudioIndie` = inferencia de HermiT materializada
- **Validación cruzada SPARQL 1.1 ↔ Cypher: 10/10 conjuntos idénticos**
  (tabla completa en `data/rdf/reporte_fase4.json`)
- Evidencia: `etl/fase2_limpieza.py`, `etl/fase4_*.py`, `etl/fase5_*.py`

## 5. Pipeline Text-to-Cypher con LLM local (25%)

### 5.1 Few-shot + escudo anti-alucinaciones (evolución por hallazgo)

| Capa | Nació de | Qué caza |
|---|---|---|
| Few-shot estricto | pruebas iniciales | patrones por coma, WHERE con años, rechazos honestos |
| Lint sintáctico | `{gt: 2015}` mongo-ideado | sintaxis no-Cypher |
| Lint topológico → | `(:Saga)-[:ES_SECUELA_DE]->` | patrones imposibles (0 filas silenciosas) |
| → **bidireccional** | `(…Genero)<-[:APARECE_EN]-(Personaje)` v3 | flechas invertidas: valida `<-[:REL]-` con (B,REL,A) |
| → **resolución de variables** | `(v)-[:APARECE_EN]->` sin etiqueta v3 | el label se hereda de la ligadura `(v:Videojuego)` |
| Lint de fidelidad | filtro 'Sony Interactive' inventado | literales que la pregunta no contiene |
| **Lint de cobertura** | "reintentos perezosos" que borraban filtros v3 | entidades mencionadas deben estar en la consulta |
| EXPLAIN + reintento con feedback (temp 0→0.4) | esenciales del diseño | errores de parseo; convergencia de reintentos |
| Entity linking con jerarquía de confianza | prueba de usabilidad: "dark souls 2" | numerales (2≡II) → prefijo canónico → typo ≥0.90 → **sugerir sin sustituir** |
| Negativa honesta `FUERA_DE_ALCANCE` | "¿cuánto pesa?" | preguntas fuera de esquema — antes el escudo presionaba al modelo hasta que inventaba |

### 5.2 Resultados de la batería formal (evolución iterativa)

| Batería | Precisión estricta | Laxa | Hallazgo dominante de la iteración |
|---|---|---|---|
| v1 | 40% | 50% | línea base: fallos silenciosos no detectados |
| v2 | 77% | 80% | entity linking elegía coincidencias cortas ('The Witcher'); 'Switch'→'Nintendo DS' sustitución silenciosa; esquema sin `:EstudioIndie` |
| v3 | 63% | 67% | el escudo destapó fallos que antes pasaban: flechas invertidas invisibles al lint; contaminación del few-shot (CQ7); consultas perezosas |
| **v4** | **97%** | **97%** | **meta >90% superada** · 9/10 CQs al 100% · adversarial 5/5 |

- **Detalle v4 (30 corridas):** CQ2–CQ10 al 100%; CQ1 67% (2/3)
- Escudo activo en **4/30** corridas; entity linking en **3** (todas
  exitosas: 'The Witcher 3'→'The Witcher 3: Wild Hunt')
- **Batería adversarial: 5/5** — Metacritic vía paráfrasis · negativa honesta
  ante 'peso' · personaje principal vía entity linking · sugerencias sin
  sustitución para 'Nintendo Switch' y 'Nintendo EPD'
- **Fallo residual documentado (3%):** el modelo ocasionalmente elide el
  join y filtra por regex sobre el título (`v.titulo =~ '.*RPG.*'`) — un
  modo semántico que ningún lint barato caza; queda como limitación
  honesta y trabajo futuro (validación de forma vs. semántica)

## 6. Interfaz web (15%)

- Chat con **respuesta en lenguaje natural primero** (determinista desde
  datos: sin superficie extra de alucinación) — rediseño tras hallazgo de
  usabilidad: la primera versión volcaba debugging y el grafo siempre
- Detalles técnicos y grafo Pyvis en desplegables; el grafo solo se ofrece
  cuando hay entidades que dibujar; **fail-soft** (la viz nunca tumba el chat)
- Capturas: respuesta simple · respuesta relacional con grafo abierto ·
  negativa honesta · corrección por entity linking

## 7. Latencias (análisis honesto vs meta <3s)

| Componente | Medido (media de 30 corridas) | Meta | Brecha |
|---|---|---|---|
| Neo4j | **6 ms** | — | sobrado ✅ |
| LLM (CPU, 16 hilos, qwen2.5-coder:3b) | **8.4 s** (3.8–8.1 s típico) | — | cuello de botella |
| End-to-end | **~8.5 s** | <3 s | ⚠️ 2.8× la meta |

- La meta <3s **no se alcanza en CPU** con un 3B; documentado honestamente.
- Mitigaciones aplicadas: `keep_alive: 1h` (eliminó recargas de 40-60s),
  few-shot compacto por patrones, `temperature 0` (respuesta más corta).
- Mitigaciones propuestas/trabajo futuro: limitar `num_predict`, GPU o
  modelo 1.5B para preguntas simples, caché de consultas frecuentes.

## 8. Riesgos y mitigaciones (sección del documento, cumplida)

- Tabla de riesgos del documento vs capas implementadas (§5.1)
- La fluctuación del 3B a temp 0 (documentada con el caso "cuanto se lleva")
  → cuantificada con 3 corridas/CQ en vez de anécdota

## 9. Conclusiones y trabajo futuro

- El "RAG Estructurado" funciona: la respuesta NACE en el grafo
- Trabajo futuro: RAWG API para Switch/juegos modernos, dataset de personajes
  más amplio, GPU, razonamiento en línea en la UI

## 10. Referencias

(las 5 del documento + owlready2, rdflib, Streamlit, Pyvis, difflib/entity
linking, AppTest)

---

## ANEXOS (ruta de cada evidencia)

| Artefacto | Ruta |
|---|---|
| Ontología OWL 2 | `ontologia/videojuegos.owl` · `construir_ontologia.py` |
| Grafo RDF | `data/rdf/videojuegos_datos.ttl` · `grafo_completo.ttl/.nt` |
| Reportes JSON | `data/processed/reporte_fase2.json` · `data/rdf/reporte_fase4.json` · `evaluacion/reporte_fase8.json` |
| Validación cruzada | `etl/fase5_validacion_cruzada.py` (10/10) |
| Pipeline | `pipeline/text2cypher.py` · `demo_end2end.py` |
| UI | `app/app.py` (puerto 8501) |
| Metodología de debugging | `etl/bisect2.py` · `etl/probar_hermit.py` |
| Capturas Protégé/UI | `docs/capturas/` |
