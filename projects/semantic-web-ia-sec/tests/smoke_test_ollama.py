#!/usr/bin/env python3
"""
Prueba de humo — Fase 6 (Pipeline Text-to-Cypher con Ollama 3B).

Verifica que qwen2.5-coder:3b, corriendo LOCAL en este equipo:
  1. Entiende una de las Preguntas Objetivo del documento (CQ1, en español).
  2. Genera una consulta Cypher sintácticamente válida para el esquema del grafo.
  3. Lo hace en una latencia razonable (meta del doc: <3s por consulta).

No necesita Neo4j corriendo: valida la SINTAXIS Cypher, no la ejecución.
"""
import json
import os
import time
import urllib.request

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _env(clave, defecto):
    """Entorno del proceso > .env del proyecto > valor por defecto."""
    if os.environ.get(clave):
        return os.environ[clave]
    ruta = os.path.join(_BASE, ".env")
    if os.path.exists(ruta):
        with open(ruta, encoding="utf8") as f:
            for linea in f:
                linea = linea.strip()
                if linea and not linea.startswith("#") and "=" in linea:
                    k, v = linea.split("=", 1)
                    if k.strip() == clave and v.strip():
                        return v.strip()
    return defecto


def _url_chat(base):
    base = base.rstrip("/")
    return base if base.endswith("/api/chat") else base + "/api/chat"


OLLAMA_URL = _url_chat(_env("OLLAMA_URL", "http://localhost:11434"))
MODEL = _env("OLLAMA_MODEL", "qwen2.5-coder:3b")

# --- Esquema del grafo (7 entidades del documento) ---------------------------
SCHEMA = """Esquema del grafo Neo4j (etiquetas de nodos y relaciones):

(:Videojuego {titulo, fechaLanzamiento, metacriticScore, ratingESRB})
(:Genero {nombreGenero, descripcion})
(:Desarrollador:EstudioIndie {nombreEstudio, paisOrigen, anioFundacion, esIndie})
   ↳ el label adicional EstudioIndie marca a los estudios independientes
(:Publicador {nombreEmpresa, sedeCentral})
(:Plataforma {nombrePlataforma, fabricante})
(:Personaje {nombrePersonaje, rol, primeraAparicion})
(:Saga {nombreSaga, universoNarrativo})

Relaciones:
(:Videojuego)-[:PERTENECE_A_GENERO]->(:Genero)
(:Videojuego)-[:DESARROLLADO_POR]->(:Desarrollador)
(:Videojuego)-[:PUBLICADO_POR]->(:Publicador)
(:Videojuego)-[:DISPONIBLE_EN]->(:Plataforma)
(:Personaje)-[:APARECE_EN]->(:Videojuego)
(:Videojuego)-[:PARTE_DE_SAGA]->(:Saga)
(:Videojuego)-[:ES_SECUELA_DE]->(:Videojuego)"""

# --- Few-shot estricto (mitigación de alucinaciones según el documento) ------
FEW_SHOT = [
    {
        "role": "user",
        "content": "¿En qué plataformas está disponible 'The Witcher 3'?",
    },
    {
        "role": "assistant",
        "content": "MATCH (v:Videojuego {titulo: 'The Witcher 3'})-[:DISPONIBLE_EN]->(p:Plataforma) RETURN p.nombrePlataforma AS plataforma",
    },
    {
        "role": "user",
        "content": "¿Cuáles son los 5 mejores juegos en Metacritic del género Estrategia?",
    },
    {
        "role": "assistant",
        "content": "MATCH (v:Videojuego)-[:PERTENECE_A_GENERO]->(g:Genero {nombreGenero: 'Estrategia'}) RETURN v.titulo AS titulo, v.metacriticScore AS metacritic ORDER BY v.metacriticScore DESC LIMIT 5",
    },
    {
        "role": "user",
        "content": "¿Qué juegos de acción fueron desarrollados por Naughty Dog?",
    },
    {
        "role": "assistant",
        "content": "MATCH (v:Videojuego)-[:PERTENECE_A_GENERO]->(:Genero {nombreGenero: 'Acción'}), (v)-[:DESARROLLADO_POR]->(:Desarrollador {nombreEstudio: 'Naughty Dog'}) RETURN v.titulo AS titulo",
    },
    {
        "role": "user",
        "content": "¿Qué juegos de la saga Dark Souls se lanzaron después de 2018?",
    },
    {
        "role": "assistant",
        "content": "MATCH (v:Videojuego)-[:PARTE_DE_SAGA]->(:Saga {nombreSaga: 'Dark Souls'}) WHERE v.fechaLanzamiento > 2018 RETURN v.titulo AS titulo",
    },
    {
        "role": "user",
        "content": "¿Qué desarrolladores crearon juegos disponibles en PC y Nintendo Switch?",
    },
    {
        "role": "assistant",
        "content": "MATCH (v:Videojuego)-[:DISPONIBLE_EN]->(:Plataforma {nombrePlataforma: 'PC'}), (v)-[:DISPONIBLE_EN]->(:Plataforma {nombrePlataforma: 'Nintendo Switch'}) MATCH (v)-[:DESARROLLADO_POR]->(d:Desarrollador) RETURN DISTINCT d.nombreEstudio AS estudio",
    },
    {
        "role": "user",
        "content": "¿Quién es el personaje principal de 'God of War'?",
    },
    {
        "role": "assistant",
        "content": "MATCH (p:Personaje)-[:APARECE_EN]->(v:Videojuego {titulo: 'God of War'}) RETURN p.nombrePersonaje AS personaje",
    },
    # contraste explícico: "cuánto se lleva" = puntaje (Metacritic)…
    {
        "role": "user",
        "content": "¿Cuánto se lleva 'Journey'?",
    },
    {
        "role": "assistant",
        "content": "MATCH (v:Videojuego {titulo: 'Journey'}) RETURN v.metacriticScore AS metacriticScore",
    },
    {
        "role": "user",
        "content": "¿Qué juegos son secuelas directas dentro de la saga 'God of War'?",
    },
    {
        "role": "assistant",
        "content": "MATCH (:Saga {nombreSaga: 'God of War'})<-[:PARTE_DE_SAGA]-(v:Videojuego)-[:ES_SECUELA_DE]->() RETURN v.titulo AS titulo",
    },
    {
        "role": "user",
        "content": "¿En qué año se lanzó el primer juego de la saga 'The Legend of Zelda'?",
    },
    {
        "role": "assistant",
        "content": "MATCH (:Saga {nombreSaga: 'The Legend of Zelda'})<-[:PARTE_DE_SAGA]-(v:Videojuego) RETURN v.fechaLanzamiento AS anio ORDER BY anio LIMIT 1",
    },
    {
        "role": "user",
        "content": "¿Qué personajes aparecen en los juegos de la saga 'Metal Gear' y en qué títulos?",
    },
    {
        "role": "assistant",
        "content": "MATCH (p:Personaje)-[:APARECE_EN]->(v:Videojuego)-[:PARTE_DE_SAGA]->(:Saga {nombreSaga: 'Metal Gear'}) RETURN p.nombrePersonaje AS personaje, v.titulo AS juego",
    },
    {
        "role": "user",
        "content": "¿En qué plataformas hay juegos de estudios independientes?",
    },
    {
        "role": "assistant",
        "content": "MATCH (d:EstudioIndie)<-[:DESARROLLADO_POR]-(v:Videojuego)-[:DISPONIBLE_EN]->(p:Plataforma) RETURN DISTINCT p.nombrePlataforma AS plataforma",
    },
    {
        "role": "user",
        "content": "¿Qué estudios independientes tienen juegos en PC?",
    },
    {
        "role": "assistant",
        "content": "MATCH (d:EstudioIndie)<-[:DESARROLLADO_POR]-(v:Videojuego)-[:DISPONIBLE_EN]->(:Plataforma {nombrePlataforma: 'PC'}) RETURN DISTINCT d.nombreEstudio AS estudio",
    },
    # …pero peso/ventas/precio NO: mejor negativa honesta que consulta inventada
    {
        "role": "user",
        "content": "¿Cuánto pesa 'The Witcher 3' en gigabytes?",
    },
    {
        "role": "assistant",
        "content": "FUERA_DE_ALCANCE: el peso de los juegos no existe en el esquema. Las propiedades de Videojuego disponibles son: titulo, fechaLanzamiento, metacriticScore y ratingESRB. Puedo consultar géneros, plataformas, desarrolladores, publicadores, sagas, personajes y secuelas.",
    },
    {
        "role": "user",
        "content": "¿Cuánto pesa 'Journey'?",
    },
    {
        "role": "assistant",
        "content": "FUERA_DE_ALCANCE: el peso de los juegos no existe en el esquema. Las propiedades de Videojuego disponibles son: titulo, fechaLanzamiento, metacriticScore y ratingESRB.",
    },
]

# --- Pregunta objetivo a probar (CQ1 del documento) ---------------------------
TEST_QUESTION = "¿Qué juegos RPG fueron desarrollados por FromSoftware tras 2015?"

SYSTEM_PROMPT = f"""Eres un traductor de lenguaje natural a Cypher para Neo4j.
{SCHEMA}

Reglas estrictas:
- Responde ÚNICAMENTE con la consulta Cypher, sin explicaciones ni bloques de código.
- Usa SOLO las etiquetas, propiedades y relaciones del esquema. No inventes ninguna.
- TOPOLOGÍA OBLIGATORIA: el origen y destino de cada relación son fijos. Videojuego es
  siempre el ORIGEN hacia Genero, Desarrollador, Publicador, Plataforma y Saga.
  Nunca encadenes relaciones a través de otro nodo.
- Cuando una pregunta involucra varias entidades del mismo Videojuego, usa patrones
  separados por coma: MATCH (v:Videojuego)-[:A]->(x), (v:Videojuego)-[:B]->(y)
- Las fechas se comparan como números enteros: fechaLanzamiento es el año (ej: 2015).
- Identifica TODAS las entidades que menciona la pregunta (género, desarrollador,
  plataformas, personajes, saga) y refleja CADA UNA con su propio patrón."""

def load_env(path):
    """Lee un .env simple (clave=valor) sin dependencias externas."""
    env = {}
    try:
        with open(path, encoding="utf8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    env[k.strip()] = v.strip()
    except FileNotFoundError:
        pass
    return env


def neo4j_explain(cypher):
    """Valida la consulta con EXPLAIN (parsea y planifica SIN ejecutar).

    Devuelve (es_valida, mensaje_de_error_o_None). None/False sin .env.
    """
    import base64
    import os

    env = load_env(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"))
    user = env.get("NEO4J_USER", "neo4j")
    pwd = env.get("NEO4J_PASSWORD", "")
    uri = env.get("NEO4J_URI", "http://localhost:7474")
    if not pwd:
        return None, "sin credenciales (.env)"

    body = json.dumps({"statements": [{"statement": "EXPLAIN " + cypher}]}).encode()
    req = urllib.request.Request(
        uri.rstrip("/") + "/db/neo4j/tx/commit",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Authorization": "Basic " + base64.b64encode(f"{user}:{pwd}".encode()).decode(),
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            result = json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return False, f"HTTP {e.code}: {e.read().decode()[:200]}"
    except urllib.error.URLError as e:
        return None, f"Neo4j inaccesible: {e.reason}"

    errors = result.get("errors", [])
    if errors:
        return False, errors[0].get("message", "error desconocido")[:300]
    return True, None


def main():
    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + FEW_SHOT + [
        {"role": "user", "content": TEST_QUESTION}
    ]
    payload = json.dumps(
        {"model": MODEL, "messages": messages, "stream": False, "temperature": 0}
    ).encode()

    print(f"Modelo:     {MODEL}")
    print(f"Pregunta:   {TEST_QUESTION}")
    print("-" * 60)

    start = time.time()
    req = urllib.request.Request(
        OLLAMA_URL, data=payload, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            result = json.loads(resp.read())
    except urllib.error.URLError as e:
        print(f"ERROR: no se pudo contactar a Ollama en {OLLAMA_URL}: {e}")
        raise SystemExit(1)

    elapsed = time.time() - start
    cypher = result["message"]["content"].strip()
    # Quitar bloque de código si el modelo lo envuelve igualmente
    if cypher.startswith("```"):
        cypher = "\n".join(cypher.splitlines()[1:-1]).strip()

    eval_tokens = result.get("eval_count", 0)
    print(f"Consulta generada:\n    {cypher}\n")
    print("-" * 60)
    print(f"Latencia total:  {elapsed:.2f} s")
    print(f"Tokens generados: {eval_tokens}  (~{eval_tokens/elapsed:.1f} tok/s)")

    # --- Chequeos básicos + validación estructural de aristas -------------------
    import re as _re

    # Aristas permitidas: (etiqueta_origen, RELACION, etiqueta_destino)
    ALLOWED_EDGES = {
        ("Videojuego", "PERTENECE_A_GENERO", "Genero"),
        ("Videojuego", "DESARROLLADO_POR", "Desarrollador"),
        ("Videojuego", "PUBLICADO_POR", "Publicador"),
        ("Videojuego", "DISPONIBLE_EN", "Plataforma"),
        ("Personaje", "APARECE_EN", "Videojuego"),
        ("Videojuego", "PARTE_DE_SAGA", "Saga"),
        ("Videojuego", "ES_SECUELA_DE", "Videojuego"),
    }
    VALID_RELS = {e[1] for e in ALLOWED_EDGES}
    BAD_LABELS = [":Game", ":Company", ":Console", ":Studio", ":Developer",
                  ":Publisher", ":Platform", ":Character", ":Franchise", ":SagaSeries"]

    checks = {
        "es un MATCH/RETURN": cypher.upper().startswith("MATCH") and "RETURN" in cypher.upper(),
        "usa :Videojuego": ":Videojuego" in cypher,
        "usa :Desarrollador": ":Desarrollador" in cypher,
        "usa :Genero": ":Genero" in cypher,
        "filtra el año con WHERE": bool(
            _re.search(r"WHERE.*fechaLanzamiento\s*>\s*2015", cypher, _re.S)
        ) and "{gt" not in cypher,
        "sin inventar etiquetas": not any(bad in cypher for bad in BAD_LABELS),
    }

    # Validación topológica: escanear CADA "-[:REL]->" y mirar el nodo a cada lado
    rel_re = _re.compile(r"-\[:(\w+)\]->")
    lbl_re = _re.compile(r":(\w+)")
    edge_errors, used_rels = [], set()
    for m in rel_re.finditer(cypher):
        rel = m.group(1)
        used_rels.add(rel)
        # nodo izquierdo: último '(' antes del inicio de la relación
        left_seg = cypher[: m.start()].rstrip()
        lp = left_seg.rfind("(")
        left_lbl = lbl_re.search(left_seg[lp + 1:]) if lp != -1 else None
        # nodo derecho: primer "(...)" tras el final de la relación
        after = cypher[m.end():].lstrip()
        rp = after.find(")")
        right_lbl = lbl_re.search(after[1:rp]) if after.startswith("(") and rp != -1 else None
        if left_lbl and right_lbl:
            triple = (left_lbl.group(1), rel, right_lbl.group(1))
            if triple not in ALLOWED_EDGES:
                edge_errors.append(f"({triple[0]})-[:{triple[1]}]->({triple[2]})")
    checks["todas las aristas existen en el esquema"] = (
        edge_errors == [] and bool(used_rels)
    )
    checks["topología origen→destino correcta"] = not edge_errors

    # Validación definitiva: Neo4j parsea y planifica la consulta (EXPLAIN)
    valid, err = neo4j_explain(cypher)
    if valid is None:
        print("   (EXPLAIN omitido: Neo4j inaccesible o sin credenciales)")
    else:
        checks["Neo4j acepta la consulta (EXPLAIN)"] = valid is True

    print("-" * 60)
    for name, ok in checks.items():
        print(f"  {'✅' if ok else '❌'} {name}")
    if edge_errors:
        for e in edge_errors:
            print(f"      ↳ arista inválida: {e}")
    if valid is False:
        print(f"      ↳ Neo4j: {err}")
    passed = sum(checks.values())
    print(f"\nResultado: {passed}/{len(checks)} chequeos superados")

if __name__ == "__main__":
    main()
