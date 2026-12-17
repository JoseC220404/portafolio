#!/usr/bin/env python3
"""
FASE 6 — Pipeline Text-to-Cypher con Ollama (documento: semana 6)
==================================================================
Módulo reutilizable: demo CLI, evaluación (Fase 8) e interfaz (Fase 7).

Arquitectura RAG Estructurado + escudo anti-alucinaciones de 4 capas:
  1. Lint sintáctico     — sintaxis no-Cypher (mongo-ideada, SQL…)
  2. Lint topológico     — relaciones entre labels imposibles
  3. Lint de fidelidad   — literales inventados que la pregunta no contiene
  4. EXPLAIN contra Neo4j — parse/planificación real antes de ejecutar
Reintento con retroalimentación del error y temperatura escalonada.
"""
import difflib
import json
import os
import re
import sys
import time
import unicodedata
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "tests"))
sys.path.insert(0, str(BASE / "etl"))

sys.path.insert(0, str(Path(__file__).resolve().parent))
from smoke_test_ollama import FEW_SHOT, SYSTEM_PROMPT  # noqa: E402
from fase5_carga_neo4j import cypher, cypher_rows  # noqa: E402
# Fase 9 — escudo de seguridad y auditoría trazable (módulo propio)
from security_and_audit import (  # noqa: E402
    bloqueo_escritura, evidencia_subgrafo, registrar, reporte_fuera_de_alcance,
    revisar_cypher, revisar_pregunta)

def _env(clave, defecto):
    """Precedencia: entorno del proceso > .env local > valor por defecto."""
    if os.environ.get(clave):
        return os.environ[clave]
    ruta = BASE / ".env"
    if ruta.exists():
        for linea in ruta.read_text(encoding="utf8").splitlines():
            linea = linea.strip()
            if linea and not linea.startswith("#") and "=" in linea:
                k, v = linea.split("=", 1)
                if k.strip() == clave and v.strip():
                    return v.strip()
    return defecto


def _url_chat(base):
    """Acepta 'http://host:puerto' o ya el endpoint '/api/chat' completo."""
    base = base.rstrip("/")
    return base if base.endswith("/api/chat") else base + "/api/chat"


OLLAMA_URL = _url_chat(_env("OLLAMA_URL", "http://localhost:11434"))
MODEL = _env("OLLAMA_MODEL", "qwen2.5-coder:3b")

LINT_PROHIBIDOS = [
    (r"\{\s*(gt|gte|lt|lte|ne|nin|exists)\s*:",
     "operadores estilo MongoDB ({gt: 2015}) — en Cypher se usa WHERE con >, <"),
    (r"\bdb\.", "sintaxis de shell MongoDB"),
    (r"\bSELECT\b", "SQL — esto es Cypher"),
    (r"=\s*NULL\b", "comparación con NULL — usa IS NULL"),
]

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


def forma_de(rel):
    for origen, r, destino in ALLOWED_EDGES:
        if r == rel:
            return f"({origen})-[:{rel}]->({destino})"
    return None


def extraer_cypher(texto):
    """Extrae el bloque Cypher de respuestas con cháchara/markdown."""
    m = re.search(r"```(?:cypher)?\s*([\s\S]*?)```", texto)
    if m:
        return m.group(1).strip()
    m = re.search(r"(MATCH[\s\S]*?RETURN[\s\S]*?)(?:\n\s*\n|$)", texto)
    if m:
        return m.group(1).strip()
    return texto.strip()


LABEL_EQUIV = {"EstudioIndie": "Desarrollador"}  # label extra ⊑ principal


def _norm_lbl(l):
    return LABEL_EQUIV.get(l, l)


def lint_topologia(cy):
    """Cada -[:REL]-> y cada <-[:REL]- debe conectar los labels permitidos.
    Los nodos sin etiqueta resuelven su label por la variable ligada antes.
    Para A<-[:REL]-B el triple válido es (B, REL, A)."""
    ligas = {}
    for m_l in re.finditer(r"\(\s*([A-Za-z_]\w*)\s*:\s*(\w+)", cy):
        ligas[m_l.group(1)] = m_l.group(2)
    lbl = re.compile(r":(\w+)")

    def label_de(segmento):
        m_lbl = lbl.search(segmento)
        if m_lbl:
            return m_lbl.group(1)
        var = re.match(r"\s*([A-Za-z_]\w*)", segmento)
        return ligas.get(var.group(1)) if var else None

    def nodo_antes(pos):
        izq = cy[:pos].rstrip()
        lp = izq.rfind("(")
        return izq[lp + 1:] if lp != -1 else None

    def nodo_despues(pos):
        der = cy[pos:].lstrip()
        if not der.startswith("("):
            return None
        rp = der.find(")")
        return der[1:rp] if rp != -1 else None

    flechas = [
        (re.compile(r"-\[\s*(?:[A-Za-z_]\w*\s*)?:(\w+)\s*\]->"), False),
        (re.compile(r"<-\[\s*(?:[A-Za-z_]\w*\s*)?:(\w+)\s*\]-"), True),
    ]
    for regex, invertida in flechas:
        for m in regex.finditer(cy):
            rel = m.group(1)
            if rel not in VALID_RELS:
                return False, (f"la relación :{rel} NO EXISTE en el grafo; "
                               f"las válidas son {sorted(VALID_RELS)}")
            a, b = nodo_antes(m.start()), nodo_despues(m.end())
            if a is None or b is None:
                continue
            left, right = label_de(a), label_de(b)
            if not left or not right:
                continue
            origen, destino = (right, left) if invertida else (left, right)
            triple = (_norm_lbl(origen), rel, _norm_lbl(destino))
            if triple not in ALLOWED_EDGES:
                return False, (f"patrón imposible: ({origen})-[:{rel}]->"
                               f"({destino}) — esa relación no sale de "
                               f"{origen}")
    return True, None


def _norm(s):
    t = unicodedata.normalize("NFKD", str(s))
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", t.lower())


def menciones_entidades(pregunta):
    """Entidades del grafo que la pregunta menciona: citas entre comillas o
    secuencias capitalizadas que casan (exactas o por prefijo) con un
    nombre canónico."""
    canonicos = nombres_canonicos()
    candidatas = [a or b for a, b in
                  re.findall(r"'([^']+)'|\"([^\"]+)\"", pregunta)]
    candidatas += re.findall(
        r"\b[A-ZÁÉÍÓÚÑÜ][\wáéíóúñü]*"
        r"(?:\s+[A-ZÁÉÍÓÚÑÜ][\wáéíóúñü]*)*", pregunta)
    hallazgos = []
    for m in candidatas:
        nm = _norm(m)
        # ≥4 evita falsos positivos ('Qué'→'Quest'); el umbral relativo
        # evita prefijos triviales ('Indie' no es 'Indies Zero')
        if len(nm) < 4:
            continue
        for bajo, original in canonicos.items():
            nb = _norm(bajo)
            if nm == nb or (nb.startswith(nm)
                            and len(nm) >= max(4, 0.6 * len(nb))):
                hallazgos.append((m, original))
                break
    return hallazgos


def lint_cobertura(cy, pregunta):
    """Anti-consultas-perezosas: toda entidad mencionada en la pregunta
    debe aparecer en la consulta (o su corrección canónica). Caza los
    'reintentos simplificados' que borran filtros y responden otra cosa."""
    cy_norm = _norm(cy)
    for mencion, original in menciones_entidades(pregunta):
        if _norm(mencion) not in cy_norm and _norm(original) not in cy_norm:
            return False, (f"la pregunta menciona '{mencion}' pero tu "
                           f"consulta no la filtra: incluye el patrón "
                           f"correspondiente a '{original}'")
    return True, None


def lint_fidelidad(cy, pregunta):
    """Anti-filtros-inventados: todo literal 'X' debe venir de la pregunta."""
    norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
    pq = norm(pregunta)
    for lit in re.findall(r"'([^']*)'", cy):
        if len(norm(lit)) > 1 and norm(lit) not in pq:
            return False, (f"el valor '{lit}' NO aparece en la pregunta: "
                           f"no inventes filtros que el usuario no pidió")
    return True, None


def validar(cypher_generado, pregunta="", saltar_fidelidad=False):
    """Devuelve (ok, motivo). Lint sintáctico + topológico + fidelidad + EXPLAIN.
    `saltar_fidelidad` se usa en la recuperación difusa: la sustitución la
    autoriza el sistema (título canónico), no el usuario."""
    motivo_escritura = bloqueo_escritura(cypher_generado)
    if motivo_escritura:
        return False, motivo_escritura + ". Reintenta."
    for patron, motivo in LINT_PROHIBIDOS:
        if re.search(patron, cypher_generado, re.IGNORECASE):
            return False, f"ALUCINACIÓN DETECTADA: {motivo}. Reintenta."
    ok, motivo = lint_topologia(cypher_generado)
    if not ok:
        return False, motivo + ". Reintenta."
    if not saltar_fidelidad:
        ok, motivo = lint_fidelidad(cypher_generado, pregunta)
        if not ok:
            return False, motivo + ". Reintenta."
    ok, motivo = lint_cobertura(cypher_generado, pregunta)
    if not ok:
        return False, motivo + ". Reintenta."
    try:
        cypher("EXPLAIN " + cypher_generado)
    except RuntimeError as e:
        return False, f"Neo4j rechazó la consulta: {e}. Corrige la sintaxis."
    return True, None


# ---------------- entity linking: paráfrasis del usuario → canónico ---------
_PROPS = [("Videojuego", "titulo"), ("Genero", "nombreGenero"),
          ("Desarrollador", "nombreEstudio"), ("Publicador", "nombreEmpresa"),
          ("Plataforma", "nombrePlataforma"), ("Personaje", "nombrePersonaje"),
          ("Saga", "nombreSaga")]
_CACHE_NOMBRES = None


def nombres_canonicos():
    """{nombre_lower: nombre_original} de todas las entidades del grafo."""
    global _CACHE_NOMBRES
    if _CACHE_NOMBRES is None:
        cache = {}
        for label, prop in _PROPS:
            for fila in cypher_rows(f"MATCH (n:{label}) RETURN n.{prop} AS n"):
                if fila["n"]:
                    cache[str(fila["n"]).lower()] = fila["n"]
        _CACHE_NOMBRES = cache
    return _CACHE_NOMBRES


_ROMANOS = {1: "i", 2: "ii", 3: "iii", 4: "iv", 5: "v",
            6: "vi", 7: "vii", 8: "viii", 9: "ix", 10: "x"}


def norm_numeros(s):
    """'dark souls 2' → 'dark souls ii' (el último token numérico, a romano)."""
    tokens = str(s).lower().split()
    if tokens and tokens[-1].isdigit() and int(tokens[-1]) in _ROMANOS:
        tokens[-1] = _ROMANOS[int(tokens[-1])]
    return " ".join(tokens)


def sugerir(literal):
    """Devuelve (auto_correccion_o_None, sugerencias[]).

    Jerarquía de confianza — solo se sustituye automáticamente cuando la
    corrección es inequívoca; lo dudoso se SUGIERE (nunca se cambia en
    silencio una entidad por otra distinta):
      1. numerales: 'dark souls 2' ≡ 'Dark Souls II' (exacto tras normalizar)
      2. prefijo: el canónico EXTIENDE al literal ('The Witcher 3' →
         'The Witcher 3: Wild Hunt'); evita la patología difflib de preferir
         la coincidencia más corta ('The Witcher', 'Dark Souls')
      3. typo de confianza ≥0.90 ('from software' → 'FromSoftware')
      4. resto → sugerencias para el usuario
    """
    canonicos = nombres_canonicos()
    lit = str(literal).strip()
    lit_low = lit.lower()

    # 1) numerales arábigos ↔ romanos (equivalencia semántica exacta)
    lit_norm = norm_numeros(lit_low)
    for bajo, original in canonicos.items():
        if norm_numeros(bajo) == lit_norm:
            return original, []

    # 2) el canónico extiende al literal (subtítulo añadido)
    extienden = sorted((o for b, o in canonicos.items()
                        if b.startswith(lit_low) and b != lit_low),
                       key=len)
    if extienden:
        return extienden[0], []

    # 3) typo evidente (confianza muy alta)
    cercanos = difflib.get_close_matches(lit_low, list(canonicos),
                                         n=1, cutoff=0.90)
    if cercanos:
        return canonicos[cercanos[0]], []

    # 4) nada seguro: sugerir sin sustituir
    cercanos = difflib.get_close_matches(lit_low, list(canonicos),
                                         n=3, cutoff=0.72)
    return None, [canonicos[c] for c in cercanos]


def recuperar_cypher(cypher_gen, pregunta):
    """Consulta válida pero 0 filas → recuperar con la jerarquía de confianza.
    Devuelve (cypher_corregido, notas) o (None, sugerencias_para_el_usuario)."""
    notas, sugerencias = [], []
    nuevo = cypher_gen
    for lit in re.findall(r"'([^']*)'", cypher_gen):
        if lit.lower() in nombres_canonicos():
            continue                      # el literal existe tal cual
        auto, sugs = sugerir(lit)
        if auto:
            nuevo = nuevo.replace(f"'{lit}'", f"'{auto}'")
            notas.append(f"'{lit}' → '{auto}'")
        elif sugs:
            sugerencias += sugs
    if notas:
        ok, motivo = validar(nuevo, pregunta, saltar_fidelidad=True)
        if ok:
            return nuevo, notas
    return None, sugerencias


def llamar_ollama(messages, temperature=0.0):
    payload = json.dumps({"model": MODEL, "messages": messages,
                          "stream": False, "temperature": temperature,
                          "keep_alive": "1h"}).encode()  # evita recargas a RAM
    req = urllib.request.Request(OLLAMA_URL, data=payload,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return extraer_cypher(json.loads(r.read())["message"]["content"])


def es_rechazo(texto):
    """El modelo se negó (honestamente) porque la pregunta cae fuera del
    esquema. Eso es una RESPUESTA VÁLIDA, no un error a corregir."""
    if "FUERA_DE_ALCANCE" in texto.upper():
        return True
    if "MATCH" in texto.upper():
        return False
    return bool(re.search(r"(lo siento|no tengo (la )?(capacidad|información|datos)"
                          r"|no puedo proporcionar|no disponible en (el )?grafo"
                          r"|no existe (esa|esa información|esa propiedad)"
                          r"|fuera del (alcance|esquema))",
                          texto, re.IGNORECASE))


def consultar(pregunta, max_intentos=5):
    """Pipeline completo. Devuelve dict estructurado para UI/evaluación.
    Incluye 'auditoria': reporte de seguridad trazable (Fase 9)."""
    resultado = {"pregunta": pregunta, "cypher": None, "filas": [],
                 "columnas": [], "rechazos": [], "intentos": 0,
                 "t_llm": 0.0, "t_db": 0.0}
    # S2/S3 sobre la pregunta: se corta ANTES de llamar al LLM
    rep_in = revisar_pregunta(pregunta)
    if rep_in["decision"] == "bloqueada":
        registrar(rep_in)
        resultado["bloqueada"] = rep_in["motivo"]
        resultado["auditoria"] = rep_in
        return resultado
    feedback = []
    ultimo_rep = None
    for intento in range(1, max_intentos + 1):
        resultado["intentos"] = intento
        messages = ([{"role": "system", "content": SYSTEM_PROMPT}] + FEW_SHOT
                    + [{"role": "user", "content": pregunta}] + feedback)
        temp = 0.0 if intento == 1 else 0.4
        t0 = time.time()
        cypher_gen = llamar_ollama(messages, temperature=temp)
        resultado["t_llm"] += time.time() - t0
        # negativa honesta: acogerla, no apretar al modelo hasta que invente
        if es_rechazo(cypher_gen):
            rep = reporte_fuera_de_alcance(pregunta, cypher_gen)
            registrar(rep)
            resultado["fuera_de_alcance"] = cypher_gen
            resultado["auditoria"] = rep
            return resultado
        # S1/S3/S4 sobre el Cypher: solo lectura, anti-inyección, cota (LIMIT)
        ok_sec, cy_seguro, motivo_sec, rep = revisar_cypher(cypher_gen,
                                                            pregunta)
        ultimo_rep = rep
        if not ok_sec:
            resultado["rechazos"].append(motivo_sec)
            feedback = [
                {"role": "assistant", "content": cypher_gen},
                {"role": "user", "content": f"Tu consulta fue bloqueada por "
                 f"seguridad: {motivo_sec}. Responde SOLO con una consulta "
                 f"Cypher de solo lectura que responda la pregunta."},
            ]
            continue
        cypher_gen = cy_seguro
        ok, motivo = validar(cypher_gen, pregunta)
        if ok:
            resultado["cypher"] = cypher_gen
            t0 = time.time()
            filas = cypher_rows(cypher_gen)
            resultado["t_db"] = time.time() - t0
            resultado["filas"] = filas
            resultado["columnas"] = (list(filas[0].keys()) if filas else [])
            if not filas:
                # entity linking: paráfrasis del usuario → nombre canónico
                corregido, info = recuperar_cypher(cypher_gen, pregunta)
                if corregido:
                    resultado["cypher"] = corregido
                    resultado["correccion"] = (
                        "Interpreté " + ", ".join(info) +
                        " (nombre canónico del grafo)")
                    rep["ajustes"].append("corrección de entidad canónica")
                    t0 = time.time()
                    filas = cypher_rows(corregido)
                    resultado["t_db"] += time.time() - t0
                    resultado["filas"] = filas
                    resultado["columnas"] = (list(filas[0].keys())
                                             if filas else [])
                elif info:
                    resultado["sugerencias"] = info
            if rep["decision"] == "permitida" and rep["ajustes"]:
                rep["decision"] = "permitida_con_ajuste"
            rep["cypher"] = resultado["cypher"]
            rep["evidencia"] = evidencia_subgrafo(resultado["cypher"],
                                                  resultado["filas"])
            registrar(rep)
            resultado["auditoria"] = rep
            return resultado
        resultado["rechazos"].append(motivo)
        ayuda = ""
        m_rel = re.search(r":(\w+)", motivo)
        if m_rel and forma_de(m_rel.group(1)):
            ayuda = (f" La forma correcta es: {forma_de(m_rel.group(1))}. "
                     "Responde SOLO con la consulta Cypher.")
        feedback = [
            {"role": "assistant", "content": cypher_gen},
            {"role": "user", "content": f"Tu consulta fue rechazada: {motivo}."
                                        f"{ayuda}"},
        ]
    if ultimo_rep:
        if ultimo_rep.get("decision") != "bloqueada":
            ultimo_rep["decision"] = "rechazada"
            ultimo_rep["motivo"] = (resultado["rechazos"][-1]
                                    if resultado["rechazos"] else None)
        registrar(ultimo_rep)
        resultado["auditoria"] = ultimo_rep
    return resultado
