from fastapi.testclient import TestClient
import pytest

from app.main import app
from ml.preprocess import FEATURE_NAMES


@pytest.fixture(scope="module")
def client() -> TestClient:
    with TestClient(app) as test_client:
        yield test_client


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_predict_respuesta_completa(client):
    response = client.post("/predict", json={"url": "https://www.google.com"})
    assert response.status_code == 200
    body = response.json()
    assert body["url"] == "https://www.google.com"
    assert body["prediction"] == "legitima"
    assert body["reason"] == "trusted_domain"
    assert body["confidence"] == 1.0
    assert list(body["features"]) == FEATURE_NAMES
    assert "model_prediction" in body and "model_confidence" in body


def test_phishing_no_es_override_por_reputacion(client):
    body = client.post(
        "/predict",
        json={"url": "http://paypal-secure-login.verify-account.tk/login.php"},
    ).json()
    assert body["prediction"] == "phishing"
    assert body["reason"] == "model"


def test_subdominio_de_dominio_confiable(client):
    body = client.post(
        "/predict",
        json={"url": "https://scholar.google.com/citations?user=abc"},
    ).json()
    assert body["prediction"] == "legitima"
    assert body["reason"] == "trusted_domain"


@pytest.mark.parametrize(
    "url",
    ["", "notaurl", "ftp://example.com", "https://", "x" * 3000],
)
def test_url_invalida_devuelve_422(client, url):
    assert client.post("/predict", json={"url": url}).status_code == 422


def test_campos_obligatorios(client):
    assert client.post("/predict", json={}).status_code == 422


def test_cors(client):
    response = client.options(
        "/predict",
        headers={
            "Origin": "http://localhost:5500",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert response.headers["access-control-allow-origin"] == "*"
