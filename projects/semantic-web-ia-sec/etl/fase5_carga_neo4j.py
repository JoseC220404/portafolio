#!/usr/bin/env python3
"""
FASE 5 — Carga masiva en Neo4j (documento: semana 5)
====================================================
Entrada: data/processed/*.csv (salida de la Fase 2)
Destino: Neo4j local (HTTP :7474, credenciales del .env)

Diseño alineado con el pipeline Text-to-Cypher (Fase 6):
  - labels y propiedades EXACTAMENTE como los usa el prompt few-shot
  - :Desarrollador:EstudioIndie para los indie (inferencia HermiT materializada)

Idempotente: borra el grafo anterior y recarga desde CSV.
"""
import base64
import json
import time
import urllib.request
from pathlib import Path

import pandas as pd

BASE = Path(__file__).resolve().parents[1]
PROCESSED = BASE / "data" / "processed"


def load_env(path):
    env = {}
    for line in open(path, encoding="utf8"):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


ENV = load_env(BASE / ".env")
URI = ENV.get("NEO4J_URI", "http://localhost:7474").rstrip("/")
AUTH = base64.b64encode(
    f"{ENV['NEO4J_USER']}:{ENV['NEO4J_PASSWORD']}".encode()).decode()


def cypher(query, params=None):
    body = json.dumps({"statements": [
        {"statement": query, "parameters": params or {}}]}).encode()
    req = urllib.request.Request(
        URI + "/db/neo4j/tx/commit", data=body,
        headers={"Content-Type": "application/json",
                 "Accept": "application/json",
                 "Authorization": "Basic " + AUTH})
    with urllib.request.urlopen(req, timeout=120) as r:
        resp = json.loads(r.read())
    if resp.get("errors"):
        raise RuntimeError(f"Neo4j: {resp['errors'][0].get('message')}")
    return resp["results"]


def cypher_rows(query, params=None):
    res = cypher(query, params)
    if not res:
        return []
    cols = res[0].get("columns", [])
    return [dict(zip(cols, d["row"])) for d in res[0].get("data", [])]


def lote(query, rows, tam=500, etiqueta=""):
    total = 0
    for i in range(0, len(rows), tam):
        chunk = rows[i:i + tam]
        cypher(query, {"rows": chunk})
        total += len(chunk)
        print(f"   {etiqueta} {total}/{len(rows)}", flush=True)


def main():
    print("=== FASE 5: carga masiva en Neo4j ===\n")

    # 0) estado previo + limpieza -----------------------------------------
    previo = cypher_rows("MATCH (n) RETURN count(n) AS n")[0]["n"]
    if previo:
        print(f"⚠️  había {previo} nodos previos → borrando")
        cypher("MATCH (n) DETACH DELETE n")
    else:
        print("base vacía ✓")

    # 1) índices únicos (constraints) --------------------------------------
    print("\n— creando índices únicos —")
    constraints = [
        ("Videojuego", "titulo"), ("Genero", "nombreGenero"),
        ("Desarrollador", "nombreEstudio"), ("Publicador", "nombreEmpresa"),
        ("Plataforma", "nombrePlataforma"), ("Personaje", "nombrePersonaje"),
        ("Saga", "nombreSaga"),
    ]
    for label, prop in constraints:
        cypher(f"CREATE CONSTRAINT IF NOT EXISTS FOR (n:{label}) "
               f"REQUIRE n.{prop} IS UNIQUE")
    print(f"   {len(constraints)} constraints ✓")

    # 2) leer CSVs ---------------------------------------------------------
    juegos = pd.read_csv(PROCESSED / "videojuegos.csv")
    juegos["generos"] = juegos["generos"].fillna("").map(
        lambda s: [g for g in str(s).split("|") if g])
    juegos["plataformas"] = juegos["plataformas"].fillna("").map(
        lambda s: [p for p in str(s).split("|") if p])
    generos = pd.read_csv(PROCESSED / "generos.csv")
    plataformas = pd.read_csv(PROCESSED / "plataformas.csv")
    desarrolladores = pd.read_csv(PROCESSED / "desarrolladores.csv")
    publicadores = pd.read_csv(PROCESSED / "publicadores.csv")
    sagas = pd.read_csv(PROCESSED / "sagas.csv")
    personajes = pd.read_csv(PROCESSED / "personajes.csv")
    apariciones = pd.read_csv(PROCESSED / "apariciones.csv")
    secuelas = pd.read_csv(PROCESSED / "secuelas.csv")

    def records(df):
        return json.loads(df.to_json(orient="records"))

    # 3) entidades ---------------------------------------------------------
    print("\n— entidades —")
    lote("""UNWIND $rows AS r
        MERGE (g:Genero {nombreGenero: r.nombreGenero})
        SET g.descripcion = r.descripcion""",
         records(generos), etiqueta="generos")

    lote("""UNWIND $rows AS r
        MERGE (p:Plataforma {nombrePlataforma: r.nombrePlataforma})
        SET p.fabricante = r.fabricante""",
         records(plataformas), etiqueta="plataformas")

    # el label extra :EstudioIndie materializa la inferencia de HermiT
    # (EstudioIndie ≡ Desarrollador ∧ esIndependiente=true)
    print("\n— desarrolladores (:EstudioIndie para indie) —")
    lote("""UNWIND $rows AS r
        MERGE (d:Desarrollador {nombreEstudio: r.nombreEstudio})
        SET d.paisOrigen = r.paisOrigen,
            d.anioFundacion = toInteger(r.anioFundacion),
            d.esIndie = coalesce(r.esIndie, false)
        FOREACH (_ IN CASE WHEN r.esIndie THEN [1] ELSE [] END |
            SET d:EstudioIndie)""",
         records(desarrolladores), etiqueta="desarrolladores")

    lote("""UNWIND $rows AS r
        MERGE (p:Publicador {nombreEmpresa: r.nombreEmpresa})
        SET p.sedeCentral = r.sedeCentral""",
         records(publicadores), etiqueta="publicadores")

    lote("""UNWIND $rows AS r
        MERGE (s:Saga {nombreSaga: r.nombreSaga})
        SET s.universoNarrativo = r.universoNarrativo""",
         records(sagas), etiqueta="sagas")

    lote("""UNWIND $rows AS r
        MERGE (p:Personaje {nombrePersonaje: r.nombrePersonaje})
        SET p.rol = r.rol, p.primeraAparicion = r.primeraAparicion""",
         records(personajes), etiqueta="personajes")

    # 4) videojuegos ---------------------------------------------------------
    print("\n— videojuegos —")
    lote("""UNWIND $rows AS r
        MERGE (v:Videojuego {titulo: r.titulo})
        SET v.fechaLanzamiento = toInteger(r.fechaLanzamiento),
            v.metacriticScore = toInteger(r.metacriticScore),
            v.ratingESRB = r.ratingESRB""",
         records(juegos.drop(columns=["generos", "plataformas"])),
         etiqueta="videojuegos")

    # 5) relaciones --------------------------------------------------------
    print("\n— relaciones —")
    lote("""UNWIND $rows AS r
        MATCH (v:Videojuego {titulo: r.titulo})
        MATCH (d:Desarrollador {nombreEstudio: r.desarrollador})
        MERGE (v)-[:DESARROLLADO_POR]->(d)""",
         records(juegos.dropna(subset=["desarrollador"])), etiqueta="dev")

    lote("""UNWIND $rows AS r
        MATCH (v:Videojuego {titulo: r.titulo})
        MATCH (p:Publicador {nombreEmpresa: r.publicador})
        MERGE (v)-[:PUBLICADO_POR]->(p)""",
         records(juegos.dropna(subset=["publicador"])), etiqueta="pub")

    lote("""UNWIND $rows AS r
        MATCH (v:Videojuego {titulo: r.titulo})
        MATCH (s:Saga {nombreSaga: r.saga})
        MERGE (v)-[:PARTE_DE_SAGA]->(s)""",
         records(juegos.dropna(subset=["saga"])), etiqueta="saga")

    lote("""UNWIND $rows AS r
        MATCH (v:Videojuego {titulo: r.titulo})
        UNWIND r.generos AS nombre
        MATCH (g:Genero {nombreGenero: nombre})
        MERGE (v)-[:PERTENECE_A_GENERO]->(g)""",
         records(juegos[["titulo", "generos"]]), etiqueta="genero")

    lote("""UNWIND $rows AS r
        MATCH (v:Videojuego {titulo: r.titulo})
        UNWIND r.plataformas AS nombre
        MATCH (p:Plataforma {nombrePlataforma: nombre})
        MERGE (v)-[:DISPONIBLE_EN]->(p)""",
         records(juegos[["titulo", "plataformas"]]), etiqueta="plataforma")

    lote("""UNWIND $rows AS r
        MATCH (c:Personaje {nombrePersonaje: r.nombrePersonaje})
        MATCH (v:Videojuego {titulo: r.tituloVideojuego})
        MERGE (c)-[:APARECE_EN]->(v)""",
         records(apariciones), etiqueta="apariciones")

    lote("""UNWIND $rows AS r
        MATCH (s:Videojuego {titulo: r.tituloSecuela})
        MATCH (o:Videojuego {titulo: r.tituloOriginal})
        MERGE (s)-[:ES_SECUELA_DE]->(o)""",
         records(secuelas), etiqueta="secuelas")

    # 6) verificación de conteos --------------------------------------------
    print("\n=== Verificación de conteos ===")
    esperados = {
        "Videojuego": len(juegos), "Genero": len(generos),
        "Desarrollador": len(desarrolladores), "Publicador": len(publicadores),
        "Plataforma": len(plataformas), "Personaje": len(personajes),
        "Saga": len(sagas),
    }
    todo_ok = True
    for label, esperado in esperados.items():
        real = cypher_rows(f"MATCH (n:{label}) RETURN count(n) AS n")[0]["n"]
        ok = real == esperado
        todo_ok &= ok
        print(f"  {'✅' if ok else '❌'} :{label:<14} esperado={esperado:<5} real={real}")

    rels = {
        "PERTENECE_A_GENERO": None, "DESARROLLADO_POR": None,
        "PUBLICADO_POR": None, "DISPONIBLE_EN": None,
        "APARECE_EN": len(apariciones), "PARTE_DE_SAGA": None,
        "ES_SECUELA_DE": len(secuelas),
    }
    for rel, esperado in rels.items():
        real = cypher_rows(
            f"MATCH ()-[r:{rel}]->() RETURN count(r) AS n")[0]["n"]
        if esperado is not None:
            ok = real == esperado
            todo_ok &= ok
            print(f"  {'✅' if ok else '❌'} -[:{rel}] esperado={esperado} real={real}")
        else:
            print(f"  ℹ️  -[:{rel}] {real}")

    indie_esperado = int(desarrolladores["esIndie"].sum())
    indie = cypher_rows(
        "MATCH (d:EstudioIndie) RETURN count(d) AS n")[0]["n"]
    print(f"  {'✅' if indie == indie_esperado else '❌'} "
          f":EstudioIndie (inferencia HermiT materializada) = {indie} "
          f"(esperado {indie_esperado})")

    print(f"\n{'='*60}")
    if todo_ok:
        print("✅ FASE 5 COMPLETA: grafo cargado y verificado en Neo4j")
    else:
        print("❌ discrepancias — revisar arriba")


if __name__ == "__main__":
    main()
