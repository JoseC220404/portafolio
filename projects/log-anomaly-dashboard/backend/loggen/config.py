"""Configuración compartida del generador."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class GenerationConfig:
    """Parámetros del dataset. Valores por defecto = escenario de portafolio."""

    seed: int = 42
    days: int = 7
    start: datetime = datetime(2026, 1, 5)
    base_rate: float = 22.0
    anomaly_scale: float = 1.0

    def __post_init__(self) -> None:
        if self.days < 1:
            raise ValueError("days debe ser >= 1")
        if self.base_rate <= 0:
            raise ValueError("base_rate debe ser > 0")
        if self.anomaly_scale < 0:
            raise ValueError("anomaly_scale debe ser >= 0")
