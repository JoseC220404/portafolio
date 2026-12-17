#!/usr/bin/env python3
"""Bisección FINAL — cada test en proceso fresco (veredictos sin contaminación).
Uso: bisect2.py            → búsqueda binaria automática entre 1 y 1500
     bisect2.py N [N...]   → probar N concretos"""
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
PY = str(BASE / ".venv" / "bin" / "python")


def probar(n):
    r = subprocess.run([PY, "etl/probar_hermit.py", str(n)],
                       cwd=BASE, capture_output=True, text=True, timeout=900)
    verdictos = [l for l in r.stdout.splitlines() if l in ("CONSISTENTE", "INCONSISTENTE")]
    verdict = verdictos[-1] if verdictos else f"ERROR: {r.stderr[-300:]}"
    print(f"  N={n:<6} → {verdict}", flush=True)
    return verdict == "CONSISTENTE"


if __name__ == "__main__":
    if len(sys.argv) > 1:
        for n in [int(a) for a in sys.argv[1:]]:
            probar(n)
        raise SystemExit

    lo, hi = 1, 1500
    print(f"controles: N={hi} debe ser inconsistente, N={lo} consistente", flush=True)
    assert not probar(hi), "el baseline completo dejó de ser inconsistente"
    if not probar(lo):
        print("\n🎯 inconsistente ya con 1 juego (proceso limpio) — analizar ese juego")
        raise SystemExit
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if probar(mid):
            lo = mid
        else:
            hi = mid
    print(f"\n🎯 PRIMER PREFIJO INCONSISTENTE: N={hi} "
          f"(el juego #{hi} o su interacción rompe la consistencia)")
