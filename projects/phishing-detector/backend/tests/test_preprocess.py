import math

import pytest

from ml.preprocess import (
    FEATURE_NAMES,
    count_obfuscated_chars,
    extract_features,
    is_domain_ip,
    normalize_url,
    parse_url,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("  HTTPS://WWW.Example.COM/  ", "https://example.com"),
        ("https://example.com/", "https://example.com"),
        ("https://example.com/path/", "https://example.com/path"),
        ("https://www.example.com/path", "https://example.com/path"),
        ("http://example.com/path?q=1", "http://example.com/path?q=1"),
        ("", ""),
        (None, ""),
        (123, ""),
    ],
)
def test_normalize_url(raw, expected):
    assert normalize_url(raw) == expected


def test_normalize_url_no_quita_www_del_path():
    assert normalize_url("https://example.com/www/page") == "https://example.com/www/page"


def test_extract_features_devuelve_todas_las_columnas_en_orden():
    features = extract_features("https://www.example.com/path")
    assert list(features) == FEATURE_NAMES
    assert len(features) == 19
    assert all(isinstance(v, (int, float)) for v in features.values())
    assert all(math.isfinite(v) for v in features.values())


def test_www_no_cambia_features_de_host():
    """Regresión: en PhiUSIIL el 100% de los legítimos tenían www. prefix."""
    with_www = extract_features("https://www.amazon.com")
    without = extract_features("https://amazon.com")
    for name in ("DomainLength", "NoOfSubDomain", "TLDLength"):
        assert with_www[name] == without[name], name


def test_features_de_ip_y_subdominios():
    parsed = parse_url("http://192.168.1.1/login")
    assert is_domain_ip(parsed) == 1
    features = extract_features("http://192.168.1.1/login")
    assert features["DomainLength"] == len("192.168.1.1")
    assert features["NoOfSubDomain"] == 0
    assert features["TLDLength"] == 0
    assert features["IsHTTPS"] == 0

    features = extract_features("https://a.b.example.co.uk")
    assert features["NoOfSubDomain"] == 3
    assert features["TLDLength"] == 2
    assert features["IsHTTPS"] == 1


def test_ofuscacion_y_conteos():
    url = "https://example.com/a%20b?x=1&y=2"
    features = extract_features(url)
    assert features["HasObfuscation"] == 1
    assert features["NoOfObfuscatedChar"] == count_obfuscated_chars(url) == 1
    assert features["NoOfEqualsInURL"] == 2
    assert features["NoOfQMarkInURL"] == 1
    assert features["NoOfAmpersandInURL"] == 1


def test_urls_invalidas_no_explotan():
    for url in ("", "not-a-url", "https://", "http://[::1", "http://host:badport"):
        features = extract_features(url)
        assert len(features) == len(FEATURE_NAMES)
        assert all(math.isfinite(v) for v in features.values())
