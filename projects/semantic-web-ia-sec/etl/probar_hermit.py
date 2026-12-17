#!/usr/bin/env python3
"""Un test HermiT en proceso FRESCO (sin contaminación del World de owlready2).
Uso: probar_hermit.py <n_juegos>  → imprime CONSISTENTE o INCONSISTENTE."""
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
PY = str(BASE / ".venv" / "bin" / "python")
OWL = str(BASE / "ontologia" / "videojuegos.owl")

n = int(sys.argv[1])
ttl = Path(f"/tmp/opencode/subset_{n}.ttl")

# 1) generar el subset desde la fuente (proceso aparte, determinista)
subprocess.run([PY, "etl/fase4_triplificacion.py", str(n), str(ttl)],
               cwd=BASE, check=True, capture_output=True)

# 2) merge rdflib → RDF/XML (axiomas intactos)
from rdflib import Graph, Literal, XSD

g = Graph()
g.parse(OWL, format="xml")
g.parse(str(ttl), format="turtle")
for s, p, o in list(g.triples((None, None, None))):
    if isinstance(o, Literal) and o.datatype == XSD.string and o.language is None:
        g.remove((s, p, o))
        g.add((s, p, Literal(str(o))))
merged = f"/tmp/opencode/merged_{n}.rdf"
g.serialize(merged, format="xml")

# 3) HermiT en ESTE proceso (que muere al terminar → sin contaminación)
import owlready2
from owlready2 import get_ontology, sync_reasoner_hermit

onto = get_ontology(f"file://{merged}").load()
try:
    sync_reasoner_hermit(onto)
    print("CONSISTENTE", flush=True)
except owlready2.OwlReadyInconsistentOntologyError:
    print("INCONSISTENTE", flush=True)
