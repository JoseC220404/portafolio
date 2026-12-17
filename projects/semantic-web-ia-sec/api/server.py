#!/usr/bin/env python3
"""Fase 10 — API propia (FastAPI) sobre el pipeline NL→Cypher seguro.

Expone la propuesta diferencial sin tocar la UI existente (`app/app.py`):
  GET  /health      estado de Neo4j HTTP (:7474) y Ollama (nunca lanza 5xx)
  POST /ask         pregunta NL → Cypher + respuesta fundamentada + subgrafo
                    + auditoría de seguridad + tiempos por etapa
  GET  /evaluation  resumen de `evaluacion/reporte_fase8.json`

Arranque:  uvicorn api.server:app --host 127.0.0.1 --port 8000
Variables: NEO4J_URI, OLLAMA_URL, CORS_ORIGINS, API_MAX_PREGUNTA.
"""
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "pipeline"))
sys.path.insert(0, str(BASE / "tests"))
sys.path.insert(0, str(BASE / "etl"))

import security_and_audit as sec  # noqa: E402
import text2cypher as t2c  # noqa: E402

NEO4J_URI = os.environ.get("NEO4J_URI", "http://localhost:7474").rstrip("/")
OLLAMA_BASE = os.environ.get("OLLAMA_URL", "http://localhost:11434").rstrip("/")
if OLLAMA_BASE.endswith("/api/chat"):
    OLLAMA_BASE = OLLAMA_BASE[: -len("/api/chat")]
MAX_PREGUNTA = int(os.environ.get("API_MAX_PREGUNTA",
                                  os.environ.get("SECURITY_MAX_PREGUNTA", "600")))
REPORTE = BASE / "evaluacion" / "reporte_fase8.json"

app = FastAPI(title="Semantic Web IA + Ciberseguridad API", version="1.0",
              description="NL→Cypher verificado contra el grafo, con auditoría "
                          "de seguridad y evidencia de subgrafo.")

_origenes = [o.strip() for o in os.environ.get(
    "CORS_ORIGINS",
    "http://localhost:8501,http://127.0.0.1:8501").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=_origenes,
                   allow_credentials=False, allow_methods=["GET", "POST"],
                   allow_headers=["Content-Type"])


class Pregunta(BaseModel):
    """Contrato de entrada de /ask (extra forbid + longitud acotada)."""
    model_config = ConfigDict(extra="forbid")

    pregunta: str = Field(min_length=1, max_length=MAX_PREGUNTA,
                          description="Pregunta en español sobre videojuegos")


def _ping(url, timeout=1.5):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status < 500
    except Exception:
        return False


@app.get("/health")
def health():
    """Nunca falla: informa del estado de cada dependencia por separado."""
    neo = _ping(NEO4J_URI + "/")
    oll = _ping(OLLAMA_BASE + "/api/tags")
    estado = "ok" if (neo and oll) else ("degraded" if (neo or oll) else "down")
    return {"status": estado,
            "neo4j": {"ok": neo, "uri": NEO4J_URI, "api": "http"},
            "ollama": {"ok": oll, "url": OLLAMA_BASE},
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


def _redactar(resultado):
    """Respuesta breve en español fundamentada SOLO en las filas del grafo."""
    if resultado.get("bloqueada"):
        return f"Consulta bloqueada por seguridad: {resultado['bloqueada']}"
    if resultado.get("fuera_de_alcance"):
        return f"Fuera de alcance: {resultado['fuera_de_alcance']}"
    filas = resultado.get("filas") or []
    if not filas:
        return "No se encontraron resultados en el grafo para esa consulta."
    trozos = ["; ".join(f"{k}: {v}" for k, v in f.items()) for f in filas[:5]]
    extra = (f" (mostrando 5 de {len(filas)})" if len(filas) > 5 else "")
    prefijo = (f"{resultado['correccion']}. " if resultado.get("correccion")
               else "")
    return f"{prefijo}Resultados ({len(filas)}){extra}: " + " | ".join(trozos)


@app.post("/ask")
def ask(p: Pregunta):
    t0 = time.time()
    try:
        r = t2c.consultar(p.pregunta)
    except Exception as e:  # dependencia caída (Neo4j/Ollama) → 503
        raise HTTPException(status_code=503,
                            detail=f"pipeline no disponible: {type(e).__name__}")
    aud = r.get("auditoria") or {}
    filas = r.get("filas") or []
    cypher = r.get("cypher")
    subgrafo = aud.get("evidencia") or (
        sec.evidencia_subgrafo(cypher, filas) if cypher else
        {"huella": None, "labels": [], "relaciones": [], "filas": 0,
         "columnas": [], "truncado": False})
    return {
        "pregunta": p.pregunta,
        "respuesta": _redactar(r),
        "cypher": cypher,
        "filas": filas,
        "columnas": r.get("columnas") or [],
        "subgrafo": subgrafo,
        "auditoria": aud,
        "decision": aud.get("decision"),
        "bloqueada": r.get("bloqueada"),
        "fuera_de_alcance": r.get("fuera_de_alcance"),
        "correccion": r.get("correccion"),
        "sugerencias": r.get("sugerencias") or [],
        "tiempos": {"llm_s": round(r.get("t_llm", 0.0), 3),
                    "db_s": round(r.get("t_db", 0.0), 3),
                    "api_s": round(time.time() - t0, 3)},
    }


@app.get("/evaluation")
def evaluation():
    if not REPORTE.exists():
        raise HTTPException(status_code=404,
                            detail="evaluacion/reporte_fase8.json no existe")
    try:
        d = json.loads(REPORTE.read_text(encoding="utf8"))
    except (OSError, ValueError):
        raise HTTPException(status_code=500, detail="reporte ilegible")
    adv = d.get("adversarial") or []
    return {"disponible": True,
            "meta": d.get("meta", {}),
            "precision_global": d.get("precision_global", {}),
            "precision_por_cq": d.get("precision_por_cq", {}),
            "latencia": d.get("latencia", {}),
            "corridas_con_escudo": d.get("corridas_con_escudo"),
            "corridas_con_entity_linking": d.get("corridas_con_entity_linking"),
            "adversarial_total": len(adv),
            "adversarial_ok": sum(1 for a in adv if a.get("ok"))}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1",
                port=int(os.environ.get("API_PORT", "8000")))
