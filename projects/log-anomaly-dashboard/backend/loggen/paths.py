"""Utilidades compartidas para construir rutas de tráfico normal y anómalo."""

from __future__ import annotations

import numpy as np

from .catalog import NORMAL_PATHS


def path_weights() -> np.ndarray:
    weights = np.array([weight for _, weight, _ in NORMAL_PATHS], dtype=float)
    return weights / weights.sum()


def materialize_paths(rng: np.random.Generator, templates: list[str]) -> np.ndarray:
    """Sustituye ``{id}`` por un identificador numérico aleatorio."""
    ids = rng.integers(1000, 9999, size=len(templates))
    return np.array(
        [path.replace("{id}", str(pid)) for path, pid in zip(templates, ids)],
        dtype=object,
    )
