"""Matriz numérica lista para el modelo: split temporal + escalado sin fuga.

El ``RobustScaler`` se ajusta **solo con train**; test y validación se
transforman con esos parámetros. Las etiquetas de evaluación se conservan
aparte (``y_*``) para medir, nunca como features.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.preprocessing import RobustScaler

from .preprocess import ENTITY_FEATURES, EVAL_COLUMNS, METADATA_COLUMNS
from .split import SplitBounds, add_split, temporal_bounds


@dataclass(frozen=True)
class PreparedDataset:
    feature_cols: tuple[str, ...]
    bounds: SplitBounds
    labeled: pd.DataFrame
    scaler: RobustScaler
    X_train: np.ndarray
    X_val: np.ndarray
    X_test: np.ndarray
    y_train: np.ndarray
    y_val: np.ndarray
    y_test: np.ndarray

    @property
    def sizes(self) -> dict[str, int]:
        return {
            "train": len(self.y_train),
            "val": len(self.y_val),
            "test": len(self.y_test),
        }


def prepare_dataset(
    features: pd.DataFrame,
    feature_cols: tuple[str, ...] = ENTITY_FEATURES,
    bounds: SplitBounds | None = None,
    train_ratio: float = 0.70,
    val_ratio: float = 0.15,
) -> PreparedDataset:
    cols = tuple(feature_cols)
    if not cols:
        raise ValueError("feature_cols no puede estar vacío")
    forbidden = set(cols) & (set(METADATA_COLUMNS) | set(EVAL_COLUMNS))
    if forbidden:
        raise ValueError(f"columnas no permitidas como features: {sorted(forbidden)}")
    missing = set(cols) - set(features.columns)
    if missing:
        raise ValueError(f"faltan features: {sorted(missing)}")

    bounds = bounds or temporal_bounds(features["window_start"], train_ratio, val_ratio)
    labeled = add_split(features, bounds)

    masks = {name: labeled["split"] == name for name in ("train", "val", "test")}
    empty = [name for name, mask in masks.items() if not mask.any()]
    if empty:
        raise ValueError(f"split sin filas: {empty}; ajusta bounds o ratios")

    raw = {
        name: labeled.loc[mask, list(cols)].to_numpy(dtype=np.float64)
        for name, mask in masks.items()
    }
    for name, matrix in raw.items():
        if not np.isfinite(matrix).all():
            raise ValueError(f"features no finitas en split {name}")

    scaler = RobustScaler().fit(raw["train"])
    scaled = {name: scaler.transform(matrix) for name, matrix in raw.items()}

    return PreparedDataset(
        feature_cols=cols,
        bounds=bounds,
        labeled=labeled,
        scaler=scaler,
        X_train=scaled["train"],
        X_val=scaled["val"],
        X_test=scaled["test"],
        y_train=labeled.loc[masks["train"], "is_anomalous"].to_numpy(dtype=bool),
        y_val=labeled.loc[masks["val"], "is_anomalous"].to_numpy(dtype=bool),
        y_test=labeled.loc[masks["test"], "is_anomalous"].to_numpy(dtype=bool),
    )
