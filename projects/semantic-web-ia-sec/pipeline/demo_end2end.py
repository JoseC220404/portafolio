#!/usr/bin/env python3
"""Demo CLI del pipeline (usa el módulo text2cypher.py de la Fase 6)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from text2cypher import consultar  # noqa: E402

if __name__ == "__main__":
    print("=" * 64)
    print("DEMO END-TO-END · NL → 3B → Cypher → Neo4j · con auto-corrección")
    print("=" * 64)
    resultados = []
    for pregunta in [
        "¿Qué juegos RPG fueron desarrollados por FromSoftware tras 2015?",
        "¿Cuáles son los 5 mejores juegos en Metacritic del género Estrategia?",
        "¿Qué juegos de la saga Dark Souls son secuelas directas de otro juego?",
    ]:
        print(f"\n🗣️  PREGUNTA: {pregunta}")
        r = consultar(pregunta)
        print(f"🤖 ({r['t_llm']:.1f}s, intento {r['intentos']}):\n    {r['cypher']}")
        for motivo in r["rechazos"]:
            print(f"⚠️  {motivo}")
        print(f"🗄️  NEO4J ({r['t_db'] * 1000:.0f} ms):")
        for fila in r["filas"]:
            print(f"    → {fila}")
        resultados.append((pregunta, bool(r["filas"]), r["intentos"], r["t_llm"]))
    print("\n" + "=" * 64)
    print("RESUMEN:")
    for pregunta, ok, intentos, t in resultados:
        print(f"  {'✅' if ok else '❌'} intentos={intentos}  LLM={t:.1f}s  {pregunta}")
