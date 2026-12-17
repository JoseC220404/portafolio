#!/usr/bin/env python3
"""
FASE 5 — Validación cruzada SPARQL 1.1 ↔ Cypher (documento: semana 5)
=====================================================================
Para cada una de las 10 CQs del documento:
  1. Ejecuta la consulta SPARQL sobre el grafo RDF (rdflib, .owl + .ttl)
  2. Ejecuta la consulta Cypher sobre Neo4j (HTTP :7474)
  3. Compara los CONJUNTOS de filas — deben ser idénticos

Nota de diseño: en CQ10, SPARQL usa esIndependiente=true (el axioma OWL)
mientras que Cypher usa el label :EstudioIndie (inferencia de HermiT
materializada en la carga) — mismo significado, dos paradigmas.
"""
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "etl"))

from rdflib import Graph, Literal, XSD

from fase4_validacion_sparql import CQ, filas  # noqa: E402
from fase5_carga_neo4j import cypher_rows  # noqa: E402

CYPHER = {
    "CQ1": """MATCH (v:Videojuego)-[:PERTENECE_A_GENERO]->(:Genero {nombreGenero:'RPG'}),
        (v)-[:DESARROLLADO_POR]->(:Desarrollador {nombreEstudio:'FromSoftware'})
        WHERE v.fechaLanzamiento > 2015
        RETURN v.titulo AS titulo""",
    "CQ2": """MATCH (:Videojuego {titulo:'The Witcher 3: Wild Hunt'})
        -[:DISPONIBLE_EN]->(p:Plataforma)
        RETURN p.nombrePlataforma AS plataforma""",
    "CQ3": """MATCH (:Saga {nombreSaga:'Final Fantasy'})<-[:PARTE_DE_SAGA]-(v:Videojuego)
        <-[:APARECE_EN]-(c:Personaje)
        RETURN c.nombrePersonaje AS personaje, v.titulo AS titulo""",
    "CQ4": """MATCH (:Desarrollador {nombreEstudio:'Nintendo'})<-[:DESARROLLADO_POR]-(v:Videojuego)
        -[:PUBLICADO_POR]->(p:Publicador)
        RETURN DISTINCT p.nombreEmpresa AS publicador""",
    "CQ5": """MATCH (v:Videojuego)-[:PERTENECE_A_GENERO]->(:Genero {nombreGenero:'Estrategia'})
        RETURN v.titulo AS titulo, v.metacriticScore AS score
        ORDER BY score DESC LIMIT 5""",
    "CQ6": """MATCH (:Saga {nombreSaga:'Dark Souls'})<-[:PARTE_DE_SAGA]-(v:Videojuego)
        -[:ES_SECUELA_DE]->(o:Videojuego)
        RETURN v.titulo AS secuela, o.titulo AS original""",
    "CQ7": """MATCH (v:Videojuego)-[:PARTE_DE_SAGA]->(:Saga {nombreSaga:'Super Mario'})
        RETURN v.fechaLanzamiento AS anio ORDER BY anio LIMIT 1""",
    "CQ8": """MATCH (v:Videojuego)-[:DISPONIBLE_EN]->(:Plataforma {nombrePlataforma:'PC'}),
        (v)-[:DISPONIBLE_EN]->(:Plataforma {nombrePlataforma:'Wii U'}),
        (v)-[:DESARROLLADO_POR]->(d:Desarrollador)
        RETURN DISTINCT d.nombreEstudio AS estudio""",
    "CQ9": """MATCH (:Personaje {nombrePersonaje:'Link'})-[:APARECE_EN]->(v:Videojuego)
        -[:PERTENECE_A_GENERO]->(:Genero {nombreGenero:'Aventura'})
        RETURN v.titulo AS titulo""",
    # SPARQL usa esIndependiente=true; Cypher, el label :EstudioIndie
    "CQ10": """MATCH (:EstudioIndie)<-[:DESARROLLADO_POR]-(v:Videojuego)
        -[:DISPONIBLE_EN]->(p:Plataforma)
        RETURN DISTINCT p.nombrePlataforma AS plataforma""",
}


def main():
    # grafo RDF (la mitad SPARQL de la validación)
    g = Graph()
    g.parse(str(BASE / "ontologia/videojuegos.owl"), format="xml")
    g.parse(str(BASE / "data/rdf/videojuegos_datos.ttl"), format="turtle")
    for s, p, o in list(g.triples((None, None, None))):
        if isinstance(o, Literal) and o.datatype == XSD.string and o.language is None:
            g.remove((s, p, o))
            g.add((s, p, Literal(str(o))))

    print("=== VALIDACIÓN CRUZADA SPARQL 1.1 ↔ Cypher (10 CQs) ===\n")
    pasadas = 0
    for cq, spec in CQ.items():
        sparql = {tuple(str(x) for x in f) for f in filas(g, spec["consulta"])}
        filas_cy = cypher_rows(CYPHER[cq])
        columnas = list(filas_cy[0].keys()) if filas_cy else []
        cy = {tuple(str(v) for v in (fila[c] for c in columnas))
              for fila in filas_cy}
        ok = sparql == cy
        pasadas += ok
        icono = "✅" if ok else "❌"
        print(f"{icono} {cq}: SPARQL {len(sparql)} filas | Cypher {len(cy)} filas")
        if not ok:
            print(f"      solo SPARQL: {sorted(sparql - cy)[:4]}")
            print(f"      solo Cypher: {sorted(cy - sparql)[:4]}")

    print(f"\n{'='*60}")
    print(f"CQs idénticas en ambos motores: {pasadas}/{len(CQ)}")
    if pasadas == len(CQ):
        print("✅ VALIDACIÓN CRUZADA COMPLETA: RDF y Neo4j responden lo mismo")


if __name__ == "__main__":
    main()
