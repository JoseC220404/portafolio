"""Extracción de features desde URLs para detección de phishing."""

import re
from urllib.parse import urlparse


FEATURE_NAMES = [
    "URLLength",
    "DomainLength",
    "IsDomainIP",
    "NoOfSubDomain",
    "TLDLength",
    "CharContinuationRate",
    "HasObfuscation",
    "NoOfObfuscatedChar",
    "ObfuscationRatio",
    "NoOfLettersInURL",
    "LetterRatioInURL",
    "NoOfDegitsInURL",
    "DegitRatioInURL",
    "NoOfEqualsInURL",
    "NoOfQMarkInURL",
    "NoOfAmpersandInURL",
    "NoOfOtherSpecialCharsInURL",
    "SpacialCharRatioInURL",
    "IsHTTPS",
]

_IPV4_RE = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")
_OBFUSCATED_RE = re.compile(r"%[0-9A-Fa-f]{2}")


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

def parse_url(url: str) -> dict:
    """Parsea una URL en sus componentes. Devuelve dict vacío si es inválida."""
    if not url or not isinstance(url, str):
        return {}

    try:
        parsed = urlparse(url)
    except ValueError:
        return {}

    try:
        host = parsed.hostname
        port = parsed.port
    except ValueError:
        return {}

    return {
        "scheme": (parsed.scheme or "").lower() or None,
        "host": host.lower() if host else None,
        "port": port,
        "path": parsed.path or None,
        "query": parsed.query or None,
        "fragment": parsed.fragment or None,
    }


# ---------------------------------------------------------------------------
# Features que dependen del parse
# ---------------------------------------------------------------------------

def domain_length(parsed: dict) -> int:
    """Longitud del host (dominio + subdominios, sin puerto)."""
    host = parsed.get("host")
    return len(host) if host else 0


def is_domain_ip(parsed: dict) -> int:
    """1 si el host es una IPv4 cruda, 0 en caso contrario."""
    host = parsed.get("host")
    if not host:
        return 0
    return 1 if _IPV4_RE.match(host) else 0


def count_subdomains(parsed: dict) -> int:
    """Número de subdominios en el host. Mínimo 0.

    Devuelve 0 si el host es una IP (una IP no tiene subdominios).
    Heurística: puntos - 1. No maneja TLDs compuestos (co.uk).
    """
    if is_domain_ip(parsed):
        return 0
    host = parsed.get("host")
    if not host:
        return 0
    return max(0, host.count(".") - 1)


def tld_length(parsed: dict) -> int:
    """Longitud de la última etiqueta del host (el TLD).

    Devuelve 0 si el host es una IP (una IP no tiene TLD).
    """
    if is_domain_ip(parsed):
        return 0
    host = parsed.get("host")
    if not host or "." not in host:
        return 0
    return len(host.rsplit(".", 1)[-1])


def is_https(parsed: dict) -> int:
    """1 si el scheme es https, 0 en caso contrario."""
    return 1 if parsed.get("scheme") == "https" else 0


# ---------------------------------------------------------------------------
# Features que solo necesitan el string crudo
# ---------------------------------------------------------------------------

def url_length(url: str) -> int:
    """Longitud total de la URL."""
    return len(url) if url else 0


def count_letters(url: str) -> int:
    """Número de letras ASCII en la URL completa."""
    return sum(c.isalpha() and c.isascii() for c in url) if url else 0


def letter_ratio(url: str) -> float:
    """Proporción de letras sobre el total de la URL."""
    return count_letters(url) / len(url) if url else 0.0


def count_digits(url: str) -> int:
    """Número de dígitos en la URL completa."""
    return sum(c.isdigit() for c in url) if url else 0


def digit_ratio(url: str) -> float:
    """Proporción de dígitos sobre el total de la URL."""
    return count_digits(url) / len(url) if url else 0.0


def count_char(url: str, char: str) -> int:
    """Conteo de un carácter concreto en la URL."""
    return url.count(char) if url else 0


def special_chars_ratio(url: str) -> float:
    """Proporción de caracteres no alfanuméricos sobre el total."""
    if not url:
        return 0.0
    special = sum(not c.isalnum() for c in url)
    return special / len(url)


def count_other_special_chars(url: str) -> int:
    """Cuenta de caracteres especiales excluyendo = ? & y alfanuméricos."""
    if not url:
        return 0
    excluded = {"=", "?", "&"}
    return sum(1 for c in url if not c.isalnum() and c not in excluded)


def _longest_run(url: str, predicate) -> int:
    """Longitud de la secuencia consecutiva más larga que cumple predicate."""
    longest = 0
    current = 0
    for c in url:
        if predicate(c):
            current += 1
            if current > longest:
                longest = current
        else:
            current = 0
    return longest


def char_continuation_rate(url: str) -> float:
    """Proporción de caracteres en las secuencias más largas de letras,
    dígitos y caracteres especiales, sumadas, sobre la longitud de la URL.
    """
    if not url:
        return 0.0

    longest_letters = _longest_run(url, lambda c: c.isalpha())
    longest_digits = _longest_run(url, lambda c: c.isdigit())
    longest_specials = _longest_run(url, lambda c: not c.isalnum())

    total = longest_letters + longest_digits + longest_specials
    return total / len(url)


def has_obfuscation(url: str) -> int:
    """1 si la URL contiene secuencias tipo %XX (URL encoding)."""
    if not url:
        return 0
    return 1 if _OBFUSCATED_RE.search(url) else 0


def count_obfuscated_chars(url: str) -> int:
    """Número de secuencias %XX en la URL."""
    if not url:
        return 0
    return len(_OBFUSCATED_RE.findall(url))


def obfuscation_ratio(url: str) -> float:
    """Proporción de caracteres ofuscados sobre el total de la URL.

    Asume que cada secuencia %XX ocupa 3 caracteres en la URL original.
    """
    if not url:
        return 0.0
    return (count_obfuscated_chars(url) * 3) / len(url)


# ---------------------------------------------------------------------------
# extract_features
# ---------------------------------------------------------------------------

def extract_features(url: str) -> dict:
    """Extrae las features URL-only de una URL cruda.

    Features que solo dependen del string se calculan siempre.
    Features que dependen del parse quedan en 0 si la URL es inválida.
    """
    # 1. Features que solo necesitan el string crudo
    features = {
        "URLLength": url_length(url),
        "CharContinuationRate": char_continuation_rate(url),
        "HasObfuscation": has_obfuscation(url),
        "NoOfObfuscatedChar": count_obfuscated_chars(url),
        "ObfuscationRatio": obfuscation_ratio(url),
        "NoOfLettersInURL": count_letters(url),
        "LetterRatioInURL": letter_ratio(url),
        "NoOfDegitsInURL": count_digits(url),
        "DegitRatioInURL": digit_ratio(url),
        "NoOfEqualsInURL": count_char(url, "="),
        "NoOfQMarkInURL": count_char(url, "?"),
        "NoOfAmpersandInURL": count_char(url, "&"),
        "NoOfOtherSpecialCharsInURL": count_other_special_chars(url),
        "SpacialCharRatioInURL": special_chars_ratio(url),
    }

    # 2. Rellenar las que dependen del parse con 0 por defecto
    for name in ("DomainLength", "IsDomainIP", "NoOfSubDomain", "TLDLength", "IsHTTPS"):
        features.setdefault(name, 0)

    # 3. Si el parse funcionó, sobreescribir las que dependen de él
    parsed = parse_url(url)
    if not parsed:
        return features

    features.update({
        "DomainLength": domain_length(parsed),
        "IsDomainIP": is_domain_ip(parsed),
        "NoOfSubDomain": count_subdomains(parsed),
        "TLDLength": tld_length(parsed),
        "IsHTTPS": is_https(parsed),
    })
    return features