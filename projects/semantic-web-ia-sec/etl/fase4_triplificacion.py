#!/usr/bin/env python3
"""
FASE 4 — Triplificación RDF/Turtle (documento: semana 4)
========================================================
Entrada:  data/processed/*.csv  (salida de la Fase 2)
Salida:   data/rdf/videojuegos_datos.ttl

Esquema de IRIs (unificado con los individuos demo de la ontología):
    Videojuego  → v:<slug(titulo)>            (ej: v:Dark_Souls)
    Genero      → v:<slug(nombreGenero)>     (ej: v:RPG)
    Plataforma  → v:<slug(nombrePlataforma)>  (ej: v:PlayStation_3)
    Desarrollador → v:<slug(nombreEstudio)>
    Publicador    → v:<slug(nombreEmpresa)>
    Saga        → v:Saga_<slug(nombreSaga)>  (ej: v:Saga_Dark_Souls)
    Personaje   → v:<slug(nombrePersonaje)>  (ej: v:Solaire_de_Astora)

Así los 14 individuos demo de la Fase 3 y los ~2200 del grafo completo
comparten IRIs y se fusionan sin duplicados.
"""
import json
import re
import unicodedata
from pathlib import Path

import pandas as pd
from rdflib import RDF, OWL, XSD, Graph, Literal, Namespace, URIRef

BASE = Path(__file__).resolve().parents[1]
PROCESSED = BASE / "data" / "processed"
RDF_DIR = BASE / "data" / "rdf"
NS = Namespace("http://www.semanticweb.org/alexis/ontologies/2026/11/videojuegos#")

# ---------------------------------------------------------------- slug e IRIs
_cache = {}          # (prefijo, nombre) → IRI: mismo nombre SIEMPRE el mismo IRI
_usados = {}         # slug → nº de nombres distintos que lo reclaman
_colisiones = {}     # solo colisiones reales (nombres distintos, mismo slug)


def slug(texto: str) -> str:
    t = unicodedata.normalize("NFKD", str(texto))
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"[^A-Za-z0-9]+", "_", t).strip("_")
    return t or "SinNombre"


def iri(nombre: str, prefijo: str = "") -> URIRef:
    """IRI local, con caché: nombre repetido → mismo IRI (sin duplicar).
    Si un nombre DISTINTO produce el mismo slug → sufijo _2, _3…"""
    key = f"{prefijo}::{nombre}"
    if key in _cache:
        return _cache[key]
    s = prefijo + slug(nombre)
    if s in _usados:                      # slug ya reclamado por otro nombre
        _usados[s] += 1
        s = f"{s}_{_usados[s]}"
        _colisiones[prefijo + slug(nombre)] = _usados[prefijo + slug(nombre)]
    else:
        _usados[s] = 1
    _cache[key] = NS[s]
    return _cache[key]


def entidad(g: Graph, iri: URIRef, clase: URIRef, propiedades: dict):
    g.add((iri, RDF.type, clase))
    g.add((iri, RDF.type, OWL.NamedIndividual))
    for prop, valor in propiedades.items():
        if valor is None or (isinstance(valor, float) and pd.isna(valor)):
            continue
        g.add((iri, NS[prop], valor))


def ent_literal(texto, tipo=None):
    if texto is None or (isinstance(texto, float) and pd.isna(texto)):
        return None
    return Literal(str(texto), datatype=tipo) if tipo else Literal(str(texto))


def ent_entero(valor):
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return None
    try:
        return Literal(int(float(valor)), datatype=XSD.integer)
    except (ValueError, TypeError):
        return None


def main():
    import sys
    # uso: fase4_triplificacion.py [limite_juegos] [salida_alternativa]
    # (para bisección: la ontología .owl nunca se toca)
    limite = int(sys.argv[1]) if len(sys.argv) > 1 else None
    salida_alt = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    RDF_DIR.mkdir(parents=True, exist_ok=True)
    g = Graph()
    g.bind("v", NS)

    juegos = pd.read_csv(PROCESSED / "videojuegos.csv")
    generos = pd.read_csv(PROCESSED / "generos.csv")
    plataformas = pd.read_csv(PROCESSED / "plataformas.csv")
    desarrolladores = pd.read_csv(PROCESSED / "desarrolladores.csv")
    publicadores = pd.read_csv(PROCESSED / "publicadores.csv")
    sagas = pd.read_csv(PROCESSED / "sagas.csv")
    personajes = pd.read_csv(PROCESSED / "personajes.csv")
    apariciones = pd.read_csv(PROCESSED / "apariciones.csv")
    secuelas = pd.read_csv(PROCESSED / "secuelas.csv")

    if limite is not None:  # bisección: reducir ANTES de procesar nada
        juegos = juegos.head(limite)
        juegos_set = set(juegos["titulo"])
        apariciones = apariciones[apariciones["tituloVideojuego"].isin(juegos_set)]
        secuelas = secuelas[
            secuelas["tituloSecuela"].isin(juegos_set)
            & secuelas["tituloOriginal"].isin(juegos_set)]

    # ------------------------------------------------------------ entidades
    for _, r in generos.iterrows():
        entidad(g, iri(r["nombreGenero"]), NS.Genero,
                {"nombreGenero": ent_literal(r["nombreGenero"]),
                 "descripcion": ent_literal(r["descripcion"])})

    for _, r in plataformas.iterrows():
        entidad(g, iri(r["nombrePlataforma"]), NS.Plataforma,
                {"nombrePlataforma": ent_literal(r["nombrePlataforma"]),
                 "fabricante": ent_literal(r["fabricante"])})

    for _, r in desarrolladores.iterrows():
        indie = True if bool(r.get("esIndie", False)) else None
        entidad(g, iri(r["nombreEstudio"]), NS.Desarrollador,
                {"nombreEstudio": ent_literal(r["nombreEstudio"]),
                 "paisOrigen": ent_literal(r["paisOrigen"]),
                 "anioFundacion": ent_entero(r["anioFundacion"]),
                 # esIndependiente=True activa el axioma EstudioIndie en HermiT
                 "esIndependiente": Literal(True, datatype=XSD.boolean) if indie else None})

    for _, r in publicadores.iterrows():
        entidad(g, iri(r["nombreEmpresa"]), NS.Publicador,
                {"nombreEmpresa": ent_literal(r["nombreEmpresa"]),
                 "sedeCentral": ent_literal(r["sedeCentral"])})

    for _, r in sagas.iterrows():
        entidad(g, iri(r["nombreSaga"], prefijo="Saga_"), NS.Saga,
                {"nombreSaga": ent_literal(r["nombreSaga"]),
                 "universoNarrativo": ent_literal(r["universoNarrativo"])})

    for _, r in personajes.iterrows():
        entidad(g, iri(r["nombrePersonaje"]), NS.Personaje,
                {"nombrePersonaje": ent_literal(r["nombrePersonaje"]),
                 "rol": ent_literal(r["rol"]),
                 "primeraAparicion": ent_literal(r["primeraAparicion"])})

    # ------------------------------------------------------------- juegos
    for _, r in juegos.iterrows():
        j = iri(r["titulo"])
        entidad(g, j, NS.Videojuego,
                {"titulo": ent_literal(r["titulo"]),
                 "fechaLanzamiento": ent_entero(r["fechaLanzamiento"]),
                 "metacriticScore": ent_entero(r["metacriticScore"]),
                 "ratingESRB": ent_literal(r["ratingESRB"])})
        # relaciones (object properties de la ontología)
        if isinstance(r["desarrollador"], str):
            g.add((j, NS.desarrolladoPor, iri(r["desarrollador"])))
        if isinstance(r["publicador"], str):
            g.add((j, NS.publicadoPor, iri(r["publicador"])))
        if isinstance(r["saga"], str):
            g.add((j, NS.parteDeSaga, iri(r["saga"], prefijo="Saga_")))
        for genero in str(r["generos"]).split("|"):
            if genero:
                g.add((j, NS.perteneceAGenero, iri(genero)))
        for plat in str(r["plataformas"]).split("|"):
            if plat:
                g.add((j, NS.disponibleEn, iri(plat)))

    # ------------------------------------------------- apariciones/secuelas
    for _, r in apariciones.iterrows():
        ch = iri(r["nombrePersonaje"])
        juego = iri(r["tituloVideojuego"])   # resuelve al IRI del juego (caché)
        g.add((ch, NS.apareceEn, juego))
    for _, r in secuelas.iterrows():
        secuela = iri(r["tituloSecuela"])
        original = iri(r["tituloOriginal"])
        g.add((secuela, NS.esSecuelaDe, original))

    # ------------------------------------------------------------- salida
    salida = salida_alt or RDF_DIR / "videojuegos_datos.ttl"
    g.serialize(destination=str(salida), format="turtle")

    conteo_clases = {}
    for clase in ["Videojuego", "Genero", "Desarrollador", "Publicador",
                  "Plataforma", "Personaje", "Saga"]:
        conteo_clases[clase] = sum(1 for _ in g.subjects(RDF.type, NS[clase]))

    digitales = sum(1 for s in _usados if s[0].isdigit())
    if salida_alt is None:  # solo la corrida completa escribe stats
        stats = {
            "triples_totales": len(g),
            "individuos_por_clase": conteo_clases,
            "colisiones_slug_resueltas": _colisiones,
            "iris_que_empiezan_con_digito": digitales,
            "archivo": str(salida.relative_to(BASE)),
        }
        with open(RDF_DIR / "stats_triplificacion.json", "w", encoding="utf8") as f:
            json.dump(stats, f, ensure_ascii=False, indent=2)
        print(json.dumps(stats, ensure_ascii=False, indent=2))
    else:
        print(f"subset {limite} juegos → {len(g)} triples")
    print(f"\n✅ Triplificación completa → {salida}")


if __name__ == "__main__":
    main()
