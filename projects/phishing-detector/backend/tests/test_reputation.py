import pytest

from app.reputation import TrustedDomains


@pytest.fixture(scope="module")
def trusted() -> TrustedDomains:
    return TrustedDomains()


@pytest.mark.parametrize(
    "host",
    ["google.com", "www.google.com", "scholar.google.com", "github.com", "amazon.com"],
)
def test_dominios_populares_son_confiables(trusted, host):
    assert trusted.is_trusted(host) is True


@pytest.mark.parametrize(
    "host",
    [
        "no-existe-xyz-12345.invalid",
        "google.com.evil.tk",
        "evil.github.io",
        "phish.firebaseapp.com",
        "bit.ly",
        "t.co",
        "",
        None,
    ],
)
def test_no_hereda_reputacion_de_sufijos_peligrosos(trusted, host):
    assert trusted.is_trusted(host) is False


def test_lista_cargada(trusted):
    assert len(trusted) >= 10_000
