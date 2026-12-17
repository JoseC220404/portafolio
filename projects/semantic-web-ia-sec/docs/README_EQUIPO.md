# Semantic Web for Videogames

End-to-end semantic web project over a videogame dataset (VGChartz 2016):
raw CSV data is cleaned, converted to RDF using a custom OWL ontology,
loaded into Neo4j, and queried through a natural-language-to-Cypher
pipeline powered by a local LLM (Ollama).

## Project structure

| Path | Contents |
|---|---|
| `data/raw/` | Source dataset (`vgchartz_2016.csv`) |
| `data/processed/` | Cleaned CSV tables (games, developers, sagas, platforms, ...) |
| `data/rdf/` | Triplified graph (`grafo_completo.nt`) |
| `etl/` | Pipeline phases: cleaning (`fase2`), RDF triplification and SPARQL validation (`fase4`), Neo4j load and cross-validation (`fase5`) |
| `ontologia/` | OWL ontology (`videojuegos.owl`) built with Owlready2, HermiT reasoner checks |
| `pipeline/` | Natural language → Cypher generation with self-correction (`text2cypher.py`) and end-to-end demo (`demo_end2end.py`) |
| `app/` | Streamlit web app with interactive graph visualization (pyvis) |
| `evaluacion/` | Evaluation battery over a set of test questions (`fase8_bateria.py`) |
| `tests/` | Smoke test for the Ollama connection |
| `lib/` | Vendored frontend libraries (vis.js, tom-select) |
| `docs/` | Project report (`memoria.md`), formal report (`informe_final.docx` / `.md`) and Protégé guide (Spanish) |

## Requirements

- Python 3.11+
- [Neo4j](https://neo4j.com/download/) running locally (Community Edition is enough)
- [Ollama](https://ollama.com/) running locally with a model pulled

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Edit .env with your Neo4j credentials (HTTP API on :7474, not Bolt)
# The pipeline uses qwen2.5-coder:3b via Ollama
```

## Running the pipeline

Run the phases in order:

```bash
# Phase 2: clean the raw CSV into processed tables
python etl/fase2_limpieza.py

# Phase 4: triplify the processed data into RDF and validate with SPARQL
python etl/fase4_triplificacion.py
python etl/fase4_validacion_sparql.py

# Phase 5: load the RDF graph into Neo4j and cross-validate
python etl/fase5_carga_neo4j.py
python etl/fase5_validacion_cruzada.py
```

Then try natural-language queries against the graph:

```bash
python pipeline/demo_end2end.py
```

Or launch the web app:

```bash
streamlit run app/app.py
```

The evaluation battery (optional) measures answer quality and retry counts:

```bash
python evaluacion/fase8_bateria.py
```

## Notes

- The ontology can be inspected in Protégé (`ontologia/videojuegos.owl`);
  `etl/probar_hermit.py` runs HermiT consistency checks via Owlready2.
- Project documentation (`docs/`) is written in Spanish; the formal deliverable is `docs/informe_final.docx` (Word) with a Markdown copy in `docs/informe_final.md`.
