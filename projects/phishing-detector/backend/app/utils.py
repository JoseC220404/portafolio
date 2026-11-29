"""Puente entre URLs crudas y features del modelo."""

from ml.preprocess import extract_features, normalize_url, parse_url


def extract_vector(url: str) -> dict[str, float | int]:
    return extract_features(url)


def extract_host(url: str) -> str | None:
    """Host normalizado (sin ``www.``), para la capa de reputación."""
    return parse_url(normalize_url(url)).get("host")
