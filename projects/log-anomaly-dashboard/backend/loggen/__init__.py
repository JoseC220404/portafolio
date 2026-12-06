"""Generador reproducible de logs web sintéticos con anomalías etiquetadas."""

from .config import GenerationConfig
from .generator import LOG_COLUMNS, GeneratedDataset, generate_dataset

__all__ = ["LOG_COLUMNS", "GeneratedDataset", "GenerationConfig", "generate_dataset"]
