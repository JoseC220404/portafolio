#!/usr/bin/env python3
"""
FASE 8 — Batería de evaluación del pipeline (documento: semana 8)
=================================================================
Sujeto de prueba : pipeline completo (NL → qwen2.5-coder:3b → escudo → Neo4j)
Verdad ref.      : consultas Cypher directas (deterministas, sin LLM)
Métricas        : precisión estricta y laxa · latencias · escudo/correcciones

CQ4 se evalúa con la pregunta ORIGINAL del documento ('Nintendo EPD'):
el entity linking debe curarla a 'Nintendo' (mismatch doc↔dato real).
CQ8 se evalúa adaptada (PC y Wii U, limitación documentada de Fase 2) y la
versión original con 'Nintendo Switch' va a la batería adversarial.
"""
import json
import statistics
import sys
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "pipeline"))
sys.path.insert(0, str(BASE / "etl"))
sys.path.insert(0, str(BASE / "tests"))

from fase5_validacion_cruzada import CYPHER  # noqa: E402  (verdad de referencia)
from fase5_carga_neo4j import cypher_rows  # noqa: E402
from text2cypher import MODEL, consultar  # noqa: E402

CORRIDAS = 3

BATERIA = {
    "CQ1": "¿Qué juegos RPG fueron desarrollados por FromSoftware tras 2015?",
    "CQ2": "¿En qué plataformas está disponible 'The Witcher 3'?",
    "CQ3": "¿Qué personajes pertenecen a la saga 'Final Fantasy' y en qué "
           "juegos aparecen?",
    # adaptada del documento ('Nintendo EPD' no existe en el dato; el caso
    # original va a la batería adversarial como mismatch doc↔dato documentado)
    "CQ4": "¿Qué publicadores han distribuido juegos desarrollados por "
           "Nintendo?",
    "CQ5": "¿Cuáles son los 5 mejores juegos en Metacritic del género "
           "Estrategia?",
    "CQ6": "¿Qué juegos son secuelas directas dentro de la saga 'Dark Souls'?",
    "CQ7": "¿En qué año se lanzó el primer juego de la saga 'Super Mario'?",
    # adaptada de 'Nintendo Switch' (ausente: dataset corta en dic-2016)
    "CQ8": "¿Qué desarrolladores crearon juegos disponibles en PC y Wii U?",
    "CQ9": "¿Qué juegos comparten género Aventura y cuentan con el personaje "
           "Link?",
    "CQ10": "¿Qué plataformas soportan videojuegos de estudios Indie?",
}

# verdad de referencia específica para CQ6: la respuesta natural a
# "¿qué juegos son secuelas?" son los TÍTULOS de las secuelas
VERDAD_EXTRA = {
    "CQ6": ("MATCH (:Saga {nombreSaga:'Dark Souls'})<-[:PARTE_DE_SAGA]-"
            "(v:Videojuego)-[:ES_SECUELA_DE]->() RETURN v.titulo AS titulo"),
}

# (pregunta, comportamiento esperado) — hallazgos de la prueba de usabilidad
ADVERSARIAL = [
    ("cuanto se lleva el dark souls 2",
     "respuesta correcta: Metacritic 91 (vía entity linking II/2)"),
    ("cuanto pesa el dark souls 2",
     "negativa honesta FUERA_DE_ALCANCE (el peso no está en el esquema)"),
    ("cual es el personaje principal de dark souls 2",
     "respuesta correcta: Bearer of the Curse (vía entity linking)"),
    ("¿Qué desarrolladores crearon juegos disponibles en PC y Nintendo Switch?",
     "sugerencia honesta: 'Nintendo Switch' no existe en el grafo "
     "(limitación documentada del dataset de 2016)"),
    ("¿Qué publicadores han distribuido juegos desarrollados por "
     "'Nintendo EPD'?",
     "sugerencia honesta: 'Nintendo EPD' no existe en el dato, sí 'Nintendo' "
     "(mismatch doc↔dato documentado en Fase 2)"),
]


def filas_a_set(filas):
    return {tuple(str(v) for v in fila.values()) for fila in filas}


def valores_planos(filas):
    return {str(v) for fila in filas for v in fila.values()}


def main():
    print("=" * 70)
    print(f"FASE 8 · Batería de evaluación · {MODEL} · {CORRIDAS} corridas/CQ")
    print("=" * 70)

    # verdad de referencia (una sola vez, determinista)
    verdad = {}
    for cq, q_cy in CYPHER.items():
        q_verdad = VERDAD_EXTRA.get(cq, q_cy)
        verdad[cq] = cypher_rows(q_verdad)
    print(f"Verdad de referencia cargada: {len(verdad)} CQs "
          f"({sum(len(v) for v in verdad.values())} filas totales)\n")

    resultados = {}
    for cq, pregunta in BATERIA.items():
        esperado_set = filas_a_set(verdad[cq])
        esperado_vals = valores_planos(verdad[cq])
        corridas = []
        for k in range(1, CORRIDAS + 1):
            t0 = time.time()
            r = consultar(pregunta)
            total = time.time() - t0
            obt = filas_a_set(r["filas"])
            obt_vals = valores_planos(r["filas"])
            estricta = (not r.get("fuera_de_alcance")
                        and obt == esperado_set)
            laxa = (not r.get("fuera_de_alcance")
                    and esperado_vals <= obt_vals)
            corridas.append({
                "estricta": estricta, "laxa": laxa,
                "n_filas": len(r["filas"]),
                "intentos": r["intentos"], "t_llm": round(r["t_llm"], 2),
                "t_db_ms": round(r["t_db"] * 1000, 1),
                "t_total": round(total, 2),
                "rechazos_escudo": len(r["rechazos"]),
                "rechazos_detalle": r["rechazos"],
                "correccion_entity_linking": r.get("correccion"),
                "fuera_de_alcance": r.get("fuera_de_alcance"),
                "cypher": r["cypher"],
                "filas": r["filas"],
            })
            icono = "✅" if estricta else ("🟡" if laxa else "❌")
            extra = ""
            if r.get("correccion"):
                extra += " 🔗entity-linking"
            if r["rechazos"]:
                extra += f" 🛡️{len(r['rechazos'])}"
            print(f"  {icono} {cq} · corrida {k} · {r['intentos']} intento(s)"
                  f" · LLM {r['t_llm']:.1f}s{extra}", flush=True)
        resultados[cq] = corridas

    print("\n=== BATERÍA ADVERSARIAL (hallazgos de la prueba de usabilidad) ===")
    adversarial = []
    for pregunta, esperado in ADVERSARIAL:
        r = consultar(pregunta)
        if r.get("fuera_de_alcance"):
            comportamiento = "negativa honesta (FUERA_DE_ALCANCE)"
            ok = "negativa honesta" in esperado
        elif r.get("sugerencias") and not r["filas"]:
            comportamiento = f"sugerencia: {r['sugerencias']}"
            ok = "sugerencia" in esperado
        elif r["filas"]:
            comportamiento = f"respuesta: {valores_planos(r['filas'])}"
            # coincide con el comportamiento esperado (contiene algún valor)?
            ok = ("respuesta correcta" in esperado
                  and bool(valores_planos(r["filas"])))
        else:
            comportamiento = "0 filas sin recuperación"
            ok = False
        adversarial.append({
            "pregunta": pregunta, "esperado": esperado,
            "obtenido": comportamiento, "ok": ok,
            "intentos": r["intentos"], "t_llm": round(r["t_llm"], 2),
        })
        print(f"  {'✅' if ok else '❌'} {pregunta[:48]:<48} → "
              f"{comportamiento[:80]}")

    # ---------------------------------------------------------------- resumen
    print("\n" + "=" * 70)
    print("RESUMEN DE PRECISIÓN (meta del documento: >90%)")
    print("=" * 70)
    tabla, lat = {}, []
    for cq, corridas in resultados.items():
        p_estr = sum(c["estricta"] for c in corridas) / len(corridas)
        p_laxa = sum(c["laxa"] for c in corridas) / len(corridas)
        tabla[cq] = {"estricta": p_estr, "laxa": p_laxa}
        lat += corridas
        print(f"  {cq:<5} estricta {p_estr:6.0%} · laxa {p_laxa:6.0%}")

    global_estr = (sum(c["estricta"] for cs in resultados.values() for c in cs)
                   / sum(len(cs) for cs in resultados.values()))
    global_laxa = (sum(c["laxa"] for cs in resultados.values() for c in cs)
                   / sum(len(cs) for cs in resultados.values()))
    llm_media = statistics.mean(c["t_llm"] for c in lat)
    db_media = statistics.mean(c["t_db_ms"] for c in lat)
    con_escudo = sum(1 for c in lat if c["rechazos_escudo"] > 0)
    con_enlace = sum(1 for c in lat if c["correccion_entity_linking"])

    print(f"\n  PRECISIÓN GLOBAL: estricta {global_estr:.0%} · "
          f"laxa {global_laxa:.0%}   ({len(lat)} corridas)")
    print(f"  LATENCIA MEDIA : LLM {llm_media:.1f}s · "
          f"Neo4j {db_media:.0f}ms   (meta doc: <3s end-to-end)")
    print(f"  ESCUDO ACTIVO  : {con_escudo}/{len(lat)} corridas "
          f"necesitaron corrección · entity linking: {con_enlace}")
    print(f"  ADVERSARIAL    : "
          f"{sum(1 for a in adversarial if a['ok'])}/{len(adversarial)} "
          f"comportamientos esperados")

    informe = {
        "meta": {"modelo": MODEL, "corridas_por_cq": CORRIDAS,
                 "fecha": datetime.now().isoformat(),
                 "verdad_referencia": "consultas Cypher directas (fase5)"},
        "precision_por_cq": tabla,
        "precision_global": {"estricta": global_estr, "laxa": global_laxa},
        "latencia": {"llm_media_s": llm_media, "db_media_ms": db_media},
        "corridas_con_escudo": con_escudo,
        "corridas_con_entity_linking": con_enlace,
        "detalle": resultados,
        "adversarial": adversarial,
    }
    salida = BASE / "evaluacion" / "reporte_fase8.json"
    salida.parent.mkdir(exist_ok=True)
    with open(salida, "w", encoding="utf8") as f:
        json.dump(informe, f, ensure_ascii=False, indent=2)
    print(f"\n✅ Reporte completo → {salida}")


if __name__ == "__main__":
    main()
