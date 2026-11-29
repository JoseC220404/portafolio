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
_LEADING_WWW_RE = re.compile(r"^(https?://)www\.")


def normalize_url(url: str) -> str:
    """Normaliza una URL sin alterar su significado.

    Se elimina el prefijo ``www.`` del host a propósito: en el dataset
    PhiUSIIL el 100% de las URLs legítimas lo llevan y solo el 41% de las
    de phishing. Si se deja, ``DomainLength`` y ``NoOfSubDomain`` filtran
    la etiqueta y el modelo marca dominios legítimos sin ``www`` (p. ej.
    ``amazon.com``) como phishing. Ver docs/model_card.md.
    """
    if not url or not isinstance(url, str):
        return ""

    url = url.strip().lower()

    if url.endswith("/") and url.count("/") > 2:
        url = url.rstrip("/")

    url = _LEADING_WWW_RE.sub(r"\1", url)

    return url


def parse_url(url: str) -> dict:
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


def domain_length(parsed: dict) -> int:
    host = parsed.get("host")
    return len(host) if host else 0


def is_domain_ip(parsed: dict) -> int:
    host = parsed.get("host")
    if not host:
        return 0
    return 1 if _IPV4_RE.match(host) else 0


def count_subdomains(parsed: dict) -> int:
    if is_domain_ip(parsed):
        return 0
    host = parsed.get("host")
    if not host:
        return 0
    return max(0, host.count(".") - 1)


def tld_length(parsed: dict) -> int:
    if is_domain_ip(parsed):
        return 0
    host = parsed.get("host")
    if not host or "." not in host:
        return 0
    return len(host.rsplit(".", 1)[-1])


def is_https(parsed: dict) -> int:
    return 1 if parsed.get("scheme") == "https" else 0


def url_length(url: str) -> int:
    return len(url) if url else 0


def count_letters(url: str) -> int:
    return sum(c.isalpha() and c.isascii() for c in url) if url else 0


def letter_ratio(url: str) -> float:
    return count_letters(url) / len(url) if url else 0.0


def count_digits(url: str) -> int:
    return sum(c.isdigit() for c in url) if url else 0


def digit_ratio(url: str) -> float:
    return count_digits(url) / len(url) if url else 0.0


def count_char(url: str, char: str) -> int:
    return url.count(char) if url else 0


def special_chars_ratio(url: str) -> float:
    if not url:
        return 0.0
    special = sum(not c.isalnum() for c in url)
    return special / len(url)


def count_other_special_chars(url: str) -> int:
    if not url:
        return 0
    excluded = {"=", "?", "&"}
    return sum(1 for c in url if not c.isalnum() and c not in excluded)


def _longest_run(url: str, predicate) -> int:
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
    if not url:
        return 0.0

    longest_letters = _longest_run(url, lambda c: c.isalpha())
    longest_digits = _longest_run(url, lambda c: c.isdigit())
    longest_specials = _longest_run(url, lambda c: not c.isalnum())

    total = longest_letters + longest_digits + longest_specials
    return total / len(url)


def has_obfuscation(url: str) -> int:
    if not url:
        return 0
    return 1 if _OBFUSCATED_RE.search(url) else 0


def count_obfuscated_chars(url: str) -> int:
    if not url:
        return 0
    return len(_OBFUSCATED_RE.findall(url))


def obfuscation_ratio(url: str) -> float:
    if not url:
        return 0.0
    return (count_obfuscated_chars(url) * 3) / len(url)


def extract_features(url: str) -> dict:
    url = normalize_url(url)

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

    for name in ("DomainLength", "IsDomainIP", "NoOfSubDomain", "TLDLength", "IsHTTPS"):
        features.setdefault(name, 0)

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

    # Orden canónico: el vector de inferencia y los tests dependen de él.
    return {name: features[name] for name in FEATURE_NAMES}