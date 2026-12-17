#!/usr/bin/env python3
"""Fase 10 — Contrato de la API FastAPI (sin Ollama ni Neo4j reales).

Cubre: /health (dependencias arriba/abajo sin 5xx), /ask (válida, bloqueada,
fuera de alcance, error de pipeline → 503), validación Pydantic (vacía,
demasiado larga, campo extra → 422), CORS y /evaluation (presente/ausente).

Ejecutar:  python3 -m unittest discover -s tests -p 'test_api_contract.py' -v
"""
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "pipeline"))

if "fase5_carga_neo4j" not in sys.modules:
    _fake = types.ModuleType("fase5_carga_neo4j")
    _fake.cypher = lambda *a, **k: None
    _fake.cypher_rows = lambda *a, **k: []
    sys.modules["fase5_carga_neo4j"] = _fake

from fastapi.testclient import TestClient  # noqa: E402

from api import server as srv  # noqa: E402

CYP = ("MATCH (v:Videojuego)-[:PERTENECE_A_GENERO]->(g:Genero "
       "{nombreGenero: 'RPG'}) RETURN v.titulo LIMIT 5")

RESULTADO_OK = {
    "pregunta": "¿Qué videojuegos de RPG hay?", "cypher": CYP,
    "filas": [{"titulo": "Hollow Knight"}, {"titulo": "Celeste"}],
    "columnas": ["titulo"], "rechazos": [], "intentos": 1,
    "t_llm": 1.2345, "t_db": 0.007,
    "auditoria": {"schema": "audit/v1", "decision": "permitida",
                  "nivel": "bajo", "riesgo": 0,
                  "validaciones": [{"capa": "S1_solo_lectura", "ok": True,
                                    "motivo": None}],
                  "evidencia": {"huella": "a" * 16,
                                "labels": ["Genero", "Videojuego"],
                                "relaciones": ["PERTENECE_A_GENERO"],
                                "filas": 2, "columnas": ["titulo"],
                                "truncado": False}},
}


class TestApiContract(unittest.TestCase):

    def setUp(self):
        self.client = TestClient(srv.app)

    # ---- /health --------------------------------------------------------
    def test_health_todo_arriba(self):
        with mock.patch.object(srv, "_ping", return_value=True):
            r = self.client.get("/health")
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual(d["status"], "ok")
        self.assertTrue(d["neo4j"]["ok"])
        self.assertTrue(d["ollama"]["ok"])

    def test_health_dependencia_caida_no_falla(self):
        with mock.patch.object(srv, "_ping", side_effect=[False, True]):
            r = self.client.get("/health")
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual(d["status"], "degraded")
        self.assertFalse(d["neo4j"]["ok"])
        self.assertTrue(d["ollama"]["ok"])

    def test_health_sin_ping_real(self):
        with mock.patch.object(srv, "_ping", return_value=False):
            r = self.client.get("/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "down")

    # ---- POST /ask ------------------------------------------------------
    def test_ask_consulta_valida(self):
        with mock.patch.object(srv.t2c, "consultar",
                               return_value=RESULTADO_OK) as m:
            r = self.client.post("/ask", json={
                "pregunta": "¿Qué videojuegos de RPG hay?"})
        self.assertEqual(r.status_code, 200)
        d = r.json()
        m.assert_called_once_with("¿Qué videojuegos de RPG hay?")
        self.assertEqual(d["cypher"], CYP)
        self.assertEqual(d["decision"], "permitida")
        self.assertIn("Hollow Knight", d["respuesta"])
        self.assertEqual(d["subgrafo"]["huella"], "a" * 16)
        self.assertEqual(d["subgrafo"]["relaciones"], ["PERTENECE_A_GENERO"])
        self.assertIn("llm_s", d["tiempos"])
        self.assertIn("db_s", d["tiempos"])
        self.assertIn("api_s", d["tiempos"])
        self.assertIn("auditoria", d)
        self.assertEqual(d["auditoria"]["decision"], "permitida")

    def test_ask_bloqueada_por_seguridad(self):
        res = {"pregunta": "borra todo", "cypher": None, "filas": [],
               "columnas": [], "t_llm": 0.0, "t_db": 0.0,
               "bloqueada": "operación de escritura/administración bloqueada",
               "auditoria": {"schema": "audit/v1", "decision": "bloqueada",
                             "motivo": "operación de escritura/administración "
                                       "bloqueada", "evidencia": None}}
        with mock.patch.object(srv.t2c, "consultar", return_value=res):
            r = self.client.post("/ask", json={"pregunta": "borra todo"})
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual(d["decision"], "bloqueada")
        self.assertIn("seguridad", d["respuesta"])
        self.assertIsNone(d["cypher"])
        self.assertEqual(d["subgrafo"]["labels"], [])

    def test_ask_fuera_de_alcance(self):
        res = {"pregunta": "ventas", "cypher": None, "filas": [],
               "columnas": [], "t_llm": 0.2, "t_db": 0.0,
               "fuera_de_alcance": "FUERA_DE_ALCANCE: sin datos de ventas",
               "auditoria": {"decision": "fuera_de_alcance",
                             "evidencia": None}}
        with mock.patch.object(srv.t2c, "consultar", return_value=res):
            r = self.client.post("/ask", json={"pregunta": "ventas"})
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual(d["decision"], "fuera_de_alcance")
        self.assertIn("Fuera de alcance", d["respuesta"])

    def test_ask_sin_resultados(self):
        res = {"pregunta": "juego x", "cypher": CYP, "filas": [],
               "columnas": [], "t_llm": 0.1, "t_db": 0.0,
               "auditoria": {"decision": "permitida",
                             "evidencia": {"huella": "b" * 16,
                                           "labels": ["Videojuego"],
                                           "relaciones": [],
                                           "filas": 0,
                                           "columnas": [],
                                           "truncado": False}}}
        with mock.patch.object(srv.t2c, "consultar", return_value=res):
            r = self.client.post("/ask", json={"pregunta": "juego x"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("No se encontraron resultados", r.json()["respuesta"])
        self.assertEqual(r.json()["sugerencias"], [])

    def test_ask_error_de_pipeline_devuelve_503(self):
        with mock.patch.object(srv.t2c, "consultar",
                               side_effect=RuntimeError("neo4j caido")):
            r = self.client.post("/ask", json={"pregunta": "¿Qué juegos hay?"})
        self.assertEqual(r.status_code, 503)
        self.assertIn("pipeline no disponible", r.json()["detail"])

    def test_ask_valida_entrada(self):
        for payload in ({}, {"pregunta": ""}, {"pregunta": "x" * 10000},
                        {"pregunta": "ok", "extra": "no"}):
            with self.subTest(payload=str(payload)[:40]):
                r = self.client.post("/ask", json=payload)
                self.assertEqual(r.status_code, 422)

    # ---- /evaluation ----------------------------------------------------
    def test_evaluation_reporte_real(self):
        r = self.client.get("/evaluation")
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertTrue(d["disponible"])
        self.assertIn("estricta", d["precision_global"])
        self.assertIn("latencia", d)
        self.assertGreater(d["adversarial_total"], 0)
        self.assertNotIn("adversarial", d)

    def test_evaluation_sin_archivo_404(self):
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.object(srv, "REPORTE", Path(td) / "no.json"):
                r = self.client.get("/evaluation")
        self.assertEqual(r.status_code, 404)

    # ---- CORS -----------------------------------------------------------
    def test_cors_origen_configurado(self):
        r = self.client.get("/evaluation",
                            headers={"Origin": "http://localhost:8501"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers.get("access-control-allow-origin"),
                         "http://localhost:8501")

    def test_cors_origen_no_permitido_sin_cabecera(self):
        r = self.client.get("/evaluation",
                            headers={"Origin": "http://evil.example"})
        self.assertIsNone(r.headers.get("access-control-allow-origin"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
