#!/usr/bin/env python3
"""
FASE 4 — Validación SPARQL 1.1 (documento: semana 4)
====================================================
1. Carga ontología (videojuegos.owl) + datos (videojuegos_datos.ttl) en un grafo
2. Ejecuta las 10 CQs del documento como SPARQL y compara contra lo esperado
   (según la verificación de la Fase 2: validación cruzada ETL↔RDF)
3. Genera grafo_completo.ttl (schema + ABox fusionados, mismo IRI)
4. Verifica la CONSISTENCIA del grafo completo bajo HermiT

Notas:
  - CQ4 se evalúa con el dato real ('Nintendo'); la CQ original dice
    'Nintendo EPD' (documentado en el reporte de Fase 2).
  - CQ8 se adapta a 'PC y Wii U' porque el dataset no incluye Nintendo
    Switch (documentado en el reporte de Fase 2).
  - CQ10 consulta por esIndependiente=true (sin razonador). Con HermiT,
    la clase definida EstudioIndie equivale a lo mismo — se verifica aparte.
"""
import json
from pathlib import Path

from rdflib import Graph

BASE = Path(__file__).resolve().parents[1]
OWL = BASE / "ontologia" / "videojuegos.owl"
DATOS = BASE / "data" / "rdf" / "videojuegos_datos.ttl"
COMPLETO = BASE / "data" / "rdf" / "grafo_completo.ttl"

PREFIX = "PREFIX v: <http://www.semanticweb.org/alexis/ontologies/2026/11/videojuegos#>\n"
P = lambda q: PREFIX + q

CQ = {
    "CQ1": {
        "consulta": P("""SELECT ?titulo WHERE {
            ?j a v:Videojuego ; v:titulo ?titulo ; v:fechaLanzamiento ?anio ;
               v:desarrolladoPor ?d ; v:perteneceAGenero ?g .
            ?d v:nombreEstudio "FromSoftware" .
            ?g v:nombreGenero "RPG" .
            FILTER(?anio > 2015) }"""),
        "esperado": {"Dark Souls III"},
    },
    "CQ2": {
        "consulta": P("""SELECT ?plataforma WHERE {
            ?j a v:Videojuego ; v:titulo "The Witcher 3: Wild Hunt" ;
               v:disponibleEn ?p .
            ?p v:nombrePlataforma ?plataforma . }"""),
        "esperado": {"PC", "PlayStation 4", "Xbox One"},
    },
    "CQ3": {
        "consulta": P("""SELECT ?personaje ?titulo WHERE {
            ?s a v:Saga ; v:nombreSaga "Final Fantasy" .
            ?j v:parteDeSaga ?s ; v:titulo ?titulo .
            ?ch v:apareceEn ?j ; v:nombrePersonaje ?personaje . } ORDER BY ?personaje ?titulo"""),
        "esperado_n_juegos_personaje": ("Cloud Strife", 4),
    },
    "CQ4": {
        "consulta": P("""SELECT DISTINCT ?publicador WHERE {
            ?d v:nombreEstudio "Nintendo" .
            ?j v:desarrolladoPor ?d ; v:publicadoPor ?pub .
            ?pub v:nombreEmpresa ?publicador . } ORDER BY ?publicador"""),
        "esperado_min": 1,
    },
    "CQ5": {
        "consulta": P("""SELECT ?titulo ?score WHERE {
            ?j a v:Videojuego ; v:titulo ?titulo ; v:metacriticScore ?score ;
               v:perteneceAGenero ?g .
            ?g v:nombreGenero "Estrategia" . }
            ORDER BY DESC(?score) LIMIT 5"""),
        "esperado_primero": ("StarCraft II: Wings of Liberty", 93),
    },
    "CQ6": {
        "consulta": P("""SELECT ?secuela ?original WHERE {
            ?s a v:Saga ; v:nombreSaga "Dark Souls" .
            ?j v:parteDeSaga ?s ; v:esSecuelaDe ?o ; v:titulo ?secuela .
            ?o v:titulo ?original . }"""),
        "esperado": {("Dark Souls II", "Dark Souls"),
                     ("Dark Souls III", "Dark Souls II")},
    },
    "CQ7": {
        "consulta": P("""SELECT ?anio WHERE {
            ?s a v:Saga ; v:nombreSaga "Super Mario" .
            ?j v:parteDeSaga ?s ; v:fechaLanzamiento ?anio . }
            ORDER BY ?anio LIMIT 1"""),
        "esperado": {1985},
    },
    "CQ8": {
        "consulta": P("""SELECT DISTINCT ?estudio WHERE {
            ?j a v:Videojuego ; v:desarrolladoPor ?d ; v:disponibleEn ?pc ;
               v:disponibleEn ?wu .
            ?pc v:nombrePlataforma "PC" .
            ?wu v:nombrePlataforma "Wii U" .
            ?d v:nombreEstudio ?estudio . } ORDER BY ?estudio"""),
        "esperado_min": 1,
        "nota": "adaptada de 'Nintendo Switch' (ausente en dataset de 2016)",
    },
    "CQ9": {
        "consulta": P("""SELECT ?titulo WHERE {
            ?ch v:nombrePersonaje "Link" ; v:apareceEn ?j .
            ?j v:titulo ?titulo ; v:perteneceAGenero ?g .
            ?g v:nombreGenero "Aventura" . } ORDER BY ?titulo"""),
        "esperado_min": 10,
        "esperado_patron": "Legend of Zelda",
    },
    "CQ10": {
        "consulta": P("""SELECT DISTINCT ?plataforma WHERE {
            ?d v:esIndependiente true .
            ?j v:desarrolladoPor ?d ; v:disponibleEn ?p .
            ?p v:nombrePlataforma ?plataforma . } ORDER BY ?plataforma"""),
        "esperado": {
            "GameCube", "Nintendo 3DS", "Nintendo DS", "PC", "PlayStation 2",
            "PlayStation 3", "PlayStation 4", "PlayStation Portable",
            "PlayStation Vita", "Wii", "Wii U", "Xbox", "Xbox 360", "Xbox One",
        },
        "nota": "esIndependiente=true ≡ clase EstudioIndie (axioma OWL 2); "
                "conjunto exacto según reporte de Fase 2",
    },
}


def filas(g, consulta):
    return [tuple(str(x) for x in fila) for fila in g.query(consulta)]


def validar(g):
    resultados = {}
    for cq, spec in CQ.items():
        res = filas(g, spec["consulta"])
        ok, detalle = True, []
        if "esperado" in spec:
            esperado = {tuple(str(x) for x in
                              (e if isinstance(e, tuple) else (e,)))
                        for e in spec["esperado"]}
            obtenido = set(res)
            ok = obtenido == esperado
            detalle.append(f"esperado={sorted(esperado)} "
                           f"obtenido={sorted(obtenido)}")
        if "esperado_n_juegos_personaje" in spec:
            nombre, n = spec["esperado_n_juegos_personaje"]
            juegos = [f[1] for f in res if f[0] == nombre]
            ok = len(juegos) == n
            detalle.append(f"{nombre} aparece en {len(juegos)} juegos (esperado {n})")
        if "esperado_min" in spec:
            ok = len(res) >= spec["esperado_min"] and len(res) > 0
            detalle.append(f"{len(res)} resultados ≥ {spec['esperado_min']}")
        if "esperado_primero" in spec:
            titulo, score = spec["esperado_primero"]
            primero = res[0] if res else ("", -1)
            ok = primero[0] == titulo and int(primero[1]) == score
            detalle.append(f"primero={primero}")
        if "esperado_n" in spec:
            ok = len(res) == spec["esperado_n"]
            detalle.append(f"{len(res)} plataformas (esperado {spec['esperado_n']})")
        if "esperado_patron" in spec:
            ok = all(spec["esperado_patron"] in f[0] for f in res) and len(res) > 0
            detalle.append(f"todos contienen '{spec['esperado_patron']}': "
                           f"{ok} ({len(res)} juegos)")
        resultados[cq] = {"ok": ok, "n_resultados": len(res),
                           "detalle": "; ".join(detalle),
                           "muestra": res[:6]}
        icono = "✅" if ok else "❌"
        print(f"  {icono} {cq}: {resultados[cq]['detalle']}")
    return resultados


def normaliza_literales(g: Graph):
    """Unifica literales xsd:string tipados (owlready2/.owl) con literales
    planos (rdflib/.ttl): sin esto, el BGP de SPARQL no los cruza."""
    from rdflib import Literal, XSD
    cambios = 0
    for s, p, o in list(g.triples((None, None, None))):
        if isinstance(o, Literal) and o.datatype == XSD.string and o.language is None:
            g.remove((s, p, o))
            g.add((s, p, Literal(str(o))))
            cambios += 1
    return cambios


def main():
    g = Graph()
    g.parse(str(OWL), format="xml")
    n_owl = len(g)
    g.parse(str(DATOS), format="turtle")
    n_norm = normaliza_literales(g)
    print(f"Grafo combinado: {len(g)} triples "
          f"(ontología {n_owl} + datos {len(g) - n_owl - 0}) "
          f"· {n_norm} literales xsd:string normalizados")

    # sanity: fusión demo↔bulk — un solo publicador Namco y Solaire (demo)
    # aparece en Dark_Souls (dato) gracias a los IRIs unificados
    sanity = {
        "un_solo_NamcoBandai": len(filas(g, P(
            'SELECT ?x WHERE { ?x v:nombreEmpresa "Namco Bandai Games" }'))) == 1,
        "Solaire_en_DarkSouls": len(filas(g, P(
            'SELECT ?j WHERE { ?ch v:nombrePersonaje "Solaire de Astora" ; '
            'v:apareceEn ?j . ?j v:titulo "Dark Souls" }'))) == 1,
    }
    for k, v in sanity.items():
        print(f"  {'✅' if v else '❌'} fusión demo↔bulk: {k}")

    print("\n=== CQs en SPARQL 1.1 (validación cruzada ETL↔RDF) ===")
    resultados = validar(g)

    # grafo completo como entregable (turtle legible + nt para HermiT)
    g.serialize(destination=str(COMPLETO), format="turtle")
    completo_nt = BASE / "data" / "rdf" / "grafo_completo.nt"
    g.serialize(destination=str(completo_nt), format="nt")
    print(f"\n✅ Grafo completo → {COMPLETO}")

    # consistencia del grafo completo bajo HermiT
    print("\n=== Consistencia del grafo COMPLETO bajo HermiT ===")
    from owlready2 import get_ontology, sync_reasoner_hermit
    onto = get_ontology(completo_nt.as_uri()).load()
    try:
        sync_reasoner_hermit(onto)
        hermit = "CONSISTENTE"
        print("✅ HermiT: el grafo completo (ontología + 1.500 juegos) es CONSISTENTE")
    except Exception as e:
        hermit = f"INCONSISTENTE: {e}"
        print(f"❌ HermiT: {hermit}")

    pasadas = sum(1 for r in resultados.values() if r["ok"])
    reporte = {
        "triples_combinados": len(g),
        "sanity_fusion": sanity,
        "cq_pasadas": pasadas,
        "cq_total": len(CQ),
        "resultados": resultados,
        "hermit_grafo_completo": hermit,
    }
    salida = BASE / "data" / "rdf" / "reporte_fase4.json"
    with open(salida, "w", encoding="utf8") as f:
        json.dump(reporte, f, ensure_ascii=False, indent=2, default=str)
    print(f"\n{'='*60}\nCQs superadas: {pasadas}/{len(CQ)} · reporte → {salida}")


if __name__ == "__main__":
    main()
