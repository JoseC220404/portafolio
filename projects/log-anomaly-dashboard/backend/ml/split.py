"""Corte temporal reproducible, sin mezclar pasado y futuro.

Los tres conjuntos se separan por ``window_start``: train < val < test. Nunca
se hace un split aleatorio porque ventanas contiguas comparten contexto y
filtrarían información del futuro.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class SplitBounds:
    train_end: pd.Timestamp
    val_end: pd.Timestamp

    def __post_init__(self) -> None:
        if not self.train_end < self.val_end:
            raise ValueError("train_end debe ser anterior a val_end")

    def assign(self, window_start: pd.Series) -> pd.Series:
        labels = np.where(
            window_start < self.train_end,
            "train",
            np.where(window_start < self.val_end, "val", "test"),
        )
        return pd.Series(labels, index=window_start.index, name="split")


def temporal_bounds(
    window_start: pd.Series, train_ratio: float = 0.70, val_ratio: float = 0.15
) -> SplitBounds:
    if not 0 < train_ratio < 1:
        raise ValueError("train_ratio debe estar en (0, 1)")
    if not 0 <= val_ratio < 1:
        raise ValueError("val_ratio debe estar en [0, 1)")
    if train_ratio + val_ratio >= 1:
        raise ValueError("train_ratio + val_ratio debe ser < 1")
    if not pd.api.types.is_datetime64_any_dtype(window_start):
        raise TypeError("window_start debe ser datetime64")

    start = pd.Timestamp(window_start.min())
    end = pd.Timestamp(window_start.max())
    span = end - start
    if span <= pd.Timedelta(0):
        raise ValueError("se necesitan al menos dos ventanas distintas")

    return SplitBounds(
        train_end=start + span * train_ratio,
        val_end=start + span * (train_ratio + val_ratio),
    )


def add_split(features: pd.DataFrame, bounds: SplitBounds) -> pd.DataFrame:
    split_frame = features.copy()
    split_frame["split"] = bounds.assign(split_frame["window_start"])
    return split_frame
