import pytest

from app import model as ml_model
from app.utils import extract_host, extract_vector


@pytest.fixture(scope="module")
def predict():
    def _predict(url: str) -> dict:
        return ml_model.predict_from_features(extract_vector(url))

    return _predict


def test_artefactos_cargados():
    assert len(ml_model.feature_cols) == 19
    assert set(map(int, ml_model.model.classes_)) == {0, 1}


@pytest.mark.parametrize(
    ("url", "esperado"),
    [
        ("https://www.google.com", "legitima"),
        ("https://amazon.com", "legitima"),
        ("https://github.com", "legitima"),
        ("https://www.uclv.edu.cu", "legitima"),
        ("http://paypal-secure-login.verify-account.tk/login.php", "phishing"),
        ("http://192.168.1.1/admin", "phishing"),
        ("https://service-mitld.firebaseapp.com/", "phishing"),
    ],
)
def test_predicciones_basicas(predict, url, esperado):
    assert predict(url)["prediction"] == esperado


def test_urls_con_path_de_dominios_conocidos(predict):
    """Regresión: el modelo sin augmentar marcaba TODAS las URLs con path."""
    for url in (
        "https://github.com/torvalds",
        "https://www.uclv.edu.cu/facultades/matematica",
        "https://amazon.com/orders/123",
    ):
        assert predict(url)["prediction"] == "legitima", url


def test_prediccion_invariante_ante_www(predict):
    """Regresión del sesgo de `www.`: mismo host => mismo veredicto."""
    for url in ("https://amazon.com", "https://github.com", "https://google.com"):
        a = predict(url)
        b = predict(url.replace("://", "://www."))
        assert a["prediction"] == b["prediction"]
        assert a["confidence"] == pytest.approx(b["confidence"])


def test_confianza_acotada(predict):
    for url in ("https://google.com", "http://paypal-secure-login.tk/login"):
        result = predict(url)
        assert 0 < result["confidence"] < 1


def test_extract_host():
    assert extract_host("https://www.GitHub.com/user") == "github.com"
    assert extract_host("not-a-url") is None
