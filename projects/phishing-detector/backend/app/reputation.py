"""Capa de reputación: dominios muy populares (Tranco top 10k).

PhiUSIIL no incluye sitios populares en su clase legítima (son pequeñas
páginas sin ruta), así que el modelo marca dominios como ``github.com`` o
``amazon.com`` con rutas normales. Esta capa aplica una regla explícita y
auditable antes de la inferencia: si el host es un dominio conocido, se
devuelve ``legitima`` con ``reason="trusted_domain"``.

Se excluyen a propósito los acortadores y los hosts gratuitos: un atacante
puede alojar una página falsa en ``evil.github.io`` o ``bit.ly/...`` y no
debe heredar la reputación del dominio raíz.
"""

from pathlib import Path

TRUSTED_PATH = Path(__file__).parent / "data" / "trusted_domains.txt"

FREE_HOSTS = frozenset({
    "000webhostapp.com", "blogspot.com", "firebaseapp.com", "gitbook.io",
    "github.io", "gitlab.io", "glitch.me", "herokuapp.com", "netlify.app",
    "pages.dev", "repl.co", "r2.dev", "vercel.app", "web.app",
    "weebly.com", "weeblysite.com", "wixsite.com", "workers.dev",
    "ipfs.io",
})

SHORTENERS = frozenset({
    "bit.ly", "buff.ly", "cutt.ly", "goo.gl", "is.gd", "ow.ly",
    "rb.gy", "shorte.st", "shorturl.at", "t.co", "tinyurl.com",
})

EXCLUDED = FREE_HOSTS | SHORTENERS


class TrustedDomains:
    """Consulta O(n_labels) sobre un conjunto en memoria."""

    def __init__(self, path: Path = TRUSTED_PATH) -> None:
        self._domains = frozenset(
            line.strip().lower()
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")
        )

    def is_trusted(self, host: str | None) -> bool:
        if not host:
            return False

        host = host.lower().rstrip(".")
        labels = host.split(".")
        if len(labels) < 2:
            return False

        for excluded in EXCLUDED:
            if host == excluded or host.endswith("." + excluded):
                return False

        for i in range(len(labels) - 1):
            if ".".join(labels[i:]) in self._domains:
                return True
        return False

    def __len__(self) -> int:
        return len(self._domains)


trusted_domains = TrustedDomains()
