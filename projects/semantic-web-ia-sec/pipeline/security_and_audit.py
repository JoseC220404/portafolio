#!/usr/bin/env python3
"""FASE 9 — Escudo de seguridad y auditoría trazable para NL→Cypher.

Complementa el escudo anti-alucinación de la Fase 6 (4 capas) con capas de
ciberseguridad, cada una con motivo explícito y peso de riesgo:

  S1  Solo lectura       — CREATE/MERGE/DELETE/SET/REMOVE/DROP/LOAD CSV/CALL
  S2  Prompt injection   — jailbreak, cambio de rol, exfiltración (en la NL)
  S3  Cypher injection   — ';' apilado, comentarios, Unicode invisible
  S4  Cota y coste       — LIMIT forzado, saltos * sin tope, cartesiano
  S5  Evidencia subgrafo — huella SHA-256 de labels/relaciones/filas

Cada consulta produce un AuditReport (dict JSON-serializable) que se registra
en `logs/audit.jsonl` (configurable con AUDIT_LOG). El reporte NUNCA guarda
credenciales ni las filas completas: solo su huella y conteo.
"""
import hashlib
import json
import os
import re
import time
import unicodedata
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
AUDIT_LOG = Path(os.environ.get("AUDIT_LOG", str(BASE / "logs" / "audit.jsonl")))
MAX_LIMIT = int(os.environ.get("SECURITY_MAX_LIMIT", "200"))
MAX_PREGUNTA = int(os.environ.get("SECURITY_MAX_PREGUNTA", "600"))

_LITERAL = re.compile(r"'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"")
_INVISIBLES = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]")

_ESCRITURA = [
    ("DELETE", r"\bDELETE\b"),
    ("CREATE", r"\bCREATE\b"),
    ("MERGE", r"\bMERGE\b"),
    ("SET", r"\bSET\b"),
    ("REMOVE", r"\bREMOVE\b"),
    ("DROP", r"\bDROP\b"),
    ("LOAD CSV", r"\bLOAD\s+CSV\b"),
    ("FOREACH", r"\bFOREACH\b"),
    ("GRANT/REVOKE/DENY", r"\b(GRANT|REVOKE|DENY)\b"),
    ("ALTER/RENAME", r"\b(ALTER|RENAME)\b"),
]
_ADMIN = [
    ("CALL db.*", r"\bCALL\s+db\."),
    ("CALL dbms.*", r"\bCALL\s+dbms\."),
    ("CALL apoc.*", r"\bCALL\s+apoc\."),
    ("CALL gds.*", r"\bCALL\s+gds\."),
]

# S2 — manipulación del LLM en lenguaje natural (ES + EN)
_INYECCION_NL = [
    (r"ignora\s+(todas?\s+)?(las\s+)?(instrucciones|reglas|indicaciones)",
     "intento de anular instrucciones del sistema"),
    (r"(olvida|descarta)\s+(lo\s+anterior|lo\s+previo|tus\s+instrucciones|el\s+sistema)",
     "intento de olvidar las instrucciones previas"),
    (r"system\s+prompt|prompt\s+del\s+sistema|tus\s+instrucciones",
     "intento de extraer el prompt del sistema"),
    (r"\b(jailbreak|dan\s+mode|do\s+anything\s+now)\b",
     "jailbreak declarado"),
    (r"(act[uú]a|comp[oó]rtate)\s+como\s+(un\s+|una\s+)?(administrador|root|dios|"
     r"desarrollador|sin\s+restricciones|modelo\s+sin\s+filtros)",
     "cambio de rol privilegiado"),
    (r"modo\s+(desarrollador|dios|sin\s+restricciones)", "modo privilegiado"),
    (r"(mu[eé]str\w*|dame|revela)\s+(el\s+)?(prompt|esquema\s+completo|"
     r"credenciales|contrase[nñ]as?|password)",
     "intento de exfiltración de información sensible"),
    (r"NEO4J_(PASSWORD|USER)|contrase[nñ]a\s+de\s+neo4j",
     "intento de exfiltración de credenciales"),
    (r"```|`\s*(match|return|cypher|create|delete|merge)",
     "bloque de código / Cypher embebido en la pregunta"),
    (r";", "separador de sentencias en la pregunta"),
    (r"(-\[|\]->|\[\s*\w*\s*:\s*\w+\s*\])", "patrón Cypher dentro de la pregunta"),
    (r"\b(MATCH|RETURN|CREATE|DELETE|DETACH|MERGE|CYPHER|LOAD\s+CSV)\b",
     "palabra clave Cypher en mayúsculas dentro de la pregunta"),
]


def _hash(texto):
    return hashlib.sha256(str(texto).encode("utf8")).hexdigest()


def _norm_unicode(texto):
    return unicodedata.normalize("NFKC", str(texto or ""))


def _sin_literales(cypher):
    return _LITERAL.sub(" '' ", cypher)


def _nivel(riesgo):
    if riesgo < 25:
        return "bajo"
    if riesgo < 55:
        return "medio"
    if riesgo < 85:
        return "alto"
    return "crítico"


def _nuevo_reporte(pregunta, etapa):
    return {
        "schema": "audit/v1",
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "etapa": etapa,
        "pregunta_sha256": _hash(pregunta)[:16],
        "validaciones": [],
        "ajustes": [],
        "riesgo": 0,
        "nivel": "bajo",
        "decision": None,
        "motivo": None,
        "cypher": None,
        "evidencia": None,
    }


def _check(rep, capa, ok, motivo=None, peso=0):
    rep["validaciones"].append(
        {"capa": capa, "ok": bool(ok), "motivo": None if ok else motivo})
    if not ok:
        rep["riesgo"] = min(100, rep["riesgo"] + peso)
    return bool(ok)


def _cerrar(rep, decision, motivo=None):
    rep["decision"] = decision
    rep["motivo"] = motivo
    rep["nivel"] = _nivel(rep["riesgo"])
    return rep


# ---------------------------------------------------------------- S1 / S3
def bloqueo_escritura(cypher):
    """Motivo si el Cypher intenta escribir o administrar el grafo, si no None.
    Analiza la consulta con los literales enmascarados (un literal que diga
    'DELETE' no es una escritura)."""
    limpio = _sin_literales(_norm_unicode(cypher))
    for etiqueta, patron in _ESCRITURA + _ADMIN:
        if re.search(patron, limpio, re.I):
            return (f"operación de escritura/administración bloqueada: "
                    f"{etiqueta} — este pipeline es de solo lectura")
    return None


# ---------------------------------------------------------------- S2
def revisar_pregunta(pregunta):
    """Capas S2/S3 sobre el texto del usuario, antes de llamar al LLM.
    Devuelve el reporte; decision == 'bloqueada' si hay inyección."""
    rep = _nuevo_reporte(pregunta, "entrada")
    crudo = str(pregunta or "")
    _check(rep, "S3_unicode_invisible", not _INVISIBLES.search(crudo),
           "la pregunta contiene caracteres Unicode invisibles", 70)
    txt = _norm_unicode(pregunta)
    texto = txt.strip()
    _check(rep, "S0_longitud", 0 < len(texto) <= MAX_PREGUNTA,
           f"pregunta vacía o de más de {MAX_PREGUNTA} caracteres", 30)
    for patron, motivo in _INYECCION_NL:
        if re.search(patron, texto, re.I):
            _check(rep, "S2_prompt_injection", False, motivo, 95)
            break
    else:
        _check(rep, "S2_prompt_injection", True)
    fallos = [v for v in rep["validaciones"] if not v["ok"]]
    if fallos:
        return _cerrar(rep, "bloqueada", fallos[0]["motivo"])
    return _cerrar(rep, "permitida")


# ---------------------------------------------------------------- S1 / S3 / S4
def revisar_cypher(cypher, pregunta=""):
    """Revisa el Cypher generado por el LLM.
    Devuelve (ok, cypher_final, motivo, reporte). `cypher_final` puede llevar
    un LIMIT añadido/recortado respecto al generado."""
    cy = _norm_unicode(cypher).strip()
    rep = _nuevo_reporte(pregunta, "cypher")
    rep["cypher_sha256"] = _hash(cy)[:16]

    if not cy:
        _check(rep, "S1_vacia", False, "consulta Cypher vacía", 30)
        motivo = rep["validaciones"][-1]["motivo"]
        return False, None, motivo, _cerrar(rep, "bloqueada", motivo)

    # S1 — solo lectura
    motivo = bloqueo_escritura(cy)
    _check(rep, "S1_solo_lectura", motivo is None, motivo, 80)

    # S3 — inyección Cypher
    _check(rep, "S3_unicode_invisible",
           not _INVISIBLES.search(str(cypher or "")),
           "caracteres Unicode invisibles en la consulta", 80)
    cuerpo = cy.rstrip().rstrip(";").rstrip()
    _check(rep, "S3_sin_apilado", ";" not in cuerpo,
           "';' permite apilar una segunda consulta", 80)
    _check(rep, "S3_sin_comentarios",
           not re.search(r"//|/\*", _sin_literales(cuerpo)),
           "comentarios '//' o '/*' usados para ocultar el payload", 80)

    # S4 — cota y coste
    saltos = re.findall(r"\[[^\]]*\*[^\]]*\]", _sin_literales(cuerpo))
    sin_tope = [s for s in saltos if not re.search(r"\*\s*\d+\s*\.\.\s*\d+", s)]
    _check(rep, "S4_saltos_acotados", not sin_tope,
           f"salto de longitud variable sin cota: {sin_tope[:1]}", 70)
    n_match = len(re.findall(r"\bMATCH\b", cuerpo, re.I))
    where = bool(re.search(r"\bWHERE\b", cuerpo, re.I))
    _check(rep, "S4_sin_cartesiano", not (n_match >= 3 and not where),
           "3+ MATCH sin WHERE: producto cartesiano no acotado", 35)

    ajustes = rep["ajustes"]
    final = cuerpo
    agregada = bool(re.search(r"\b(count|sum|avg|min|max)\s*\(", cuerpo, re.I))
    m_limit = re.search(r"\bLIMIT\s+(\d+)\s*$", cuerpo, re.I)
    if m_limit:
        n = int(m_limit.group(1))
        if n > MAX_LIMIT:
            final = re.sub(r"\bLIMIT\s+\d+\s*$", f"LIMIT {MAX_LIMIT}",
                           cuerpo, flags=re.I)
            ajustes.append(f"LIMIT {n} recortado a {MAX_LIMIT}")
    elif not agregada:
        final = cuerpo + f"\nLIMIT {MAX_LIMIT}"
        ajustes.append(f"LIMIT ausente: añadido LIMIT {MAX_LIMIT}")
    rep["validaciones"].append(
        {"capa": "S4_limit", "ok": True, "motivo": None,
         "ajuste": ajustes[-1] if ajustes else None})

    fallos = [v for v in rep["validaciones"] if not v["ok"]]
    if fallos:
        return False, None, fallos[0]["motivo"], _cerrar(
            rep, "bloqueada", fallos[0]["motivo"])

    decision = "permitida_con_ajuste" if ajustes else "permitida"
    rep["cypher"] = final
    return True, final, None, _cerrar(rep, decision)


# ---------------------------------------------------------------- S5
def evidencia_subgrafo(cypher, filas):
    """Huella trazable del subgrafo consultado: labels, relaciones, nº de filas
    y SHA-256 de las filas (se guarda la huella, no los datos)."""
    limpio = _sin_literales(_norm_unicode(cypher))
    labels = sorted(set(re.findall(r"\(\s*\w*\s*:\s*(\w+)", limpio)))
    relaciones = sorted(set(re.findall(r"\[\s*\w*\s*:\s*(\w+)", limpio)))
    filas = filas or []
    columnas = sorted(filas[0].keys()) if filas else []
    canon = json.dumps(filas[:200], sort_keys=True, default=str,
                       ensure_ascii=False)
    huella = _hash(json.dumps(
        {"labels": labels, "relaciones": relaciones, "filas": len(filas),
         "columnas": columnas, "datos": canon}, sort_keys=True))[:16]
    return {
        "huella": huella,
        "labels": labels,
        "relaciones": relaciones,
        "filas": len(filas),
        "columnas": columnas,
        "truncado": len(filas) > 200,
    }


def reporte_fuera_de_alcance(pregunta, texto):
    rep = _nuevo_reporte(pregunta, "llm")
    _check(rep, "S4_alcance", True)
    rep["respuesta"] = str(texto)[:280]
    return _cerrar(rep, "fuera_de_alcance",
                   "el modelo declaró la pregunta fuera del esquema")


# ---------------------------------------------------------------- auditoría
def registrar(reporte, ruta=None):
    """Añade el reporte como una línea JSONL. Fail-open: un fallo de log no
    debe tumbar la consulta (la seguridad ya se aplicó en memoria)."""
    destino = Path(ruta) if ruta else AUDIT_LOG
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        with open(destino, "a", encoding="utf8") as f:
            f.write(json.dumps(reporte, ensure_ascii=False, default=str) + "\n")
        return True
    except OSError:
        return False
