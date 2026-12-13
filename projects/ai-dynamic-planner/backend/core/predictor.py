"""IA predictiva ligera: prediccion de duracion y merma por etapa.

Datos sinteticos -> RandomForest -> media + incertidumbre (std entre arboles).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Self

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor

from .models import ProcessStage

FEATURES: tuple[str, ...] = ("batch_size", "resource_load", "base_duration", "base_waste_rate")
DURATION_FEATURES: tuple[str, ...] = ("batch_size", "resource_load")
WASTE_FEATURES: tuple[str, ...] = ("batch_size", "resource_load", "base_waste_rate")
TARGETS: tuple[str, ...] = ("duration_ratio", "waste_real")


@dataclass(frozen=True, slots=True)
class StagePrediction:
    """Prediccion puntual con banda de incertidumbre (desviacion entre arboles)."""

    duration_mean: float
    duration_std: float
    waste_mean: float
    waste_std: float

    def to_dict(self) -> dict[str, float]:
        return {
            "duration_mean": round(self.duration_mean, 4),
            "duration_std": round(self.duration_std, 4),
            "waste_mean": round(self.waste_mean, 4),
            "waste_std": round(self.waste_std, 4),
        }


def generate_historical_data(n_runs: int = 500, seed: int = 42) -> pd.DataFrame:
    """Simula ejecuciones historicas: lote grande y recurso sobrecargado -> mas tiempo y merma."""
    if n_runs <= 0:
        raise ValueError("n_runs debe ser > 0")
    rng = np.random.default_rng(seed)
    batch = rng.uniform(10.0, 200.0, n_runs)          # tamano de lote
    load = rng.uniform(0.35, 1.50, n_runs)            # carga del recurso (utilizacion)
    base_duration = rng.uniform(0.5, 6.0, n_runs)     # tiempo de ciclo nominal
    base_waste = rng.uniform(0.01, 0.15, n_runs)      # merma nominal

    overload = np.clip(load - 1.0, 0.0, None)
    batch_factor = (batch / 100.0) ** 0.18            # economias de escala
    load_factor = 1.0 + 0.65 * overload + 0.08 * load
    duration = base_duration * batch_factor * load_factor * np.exp(rng.normal(0.0, 0.07, n_runs))
    waste = np.clip(
        base_waste + 0.06 * overload + 0.012 * (batch / 100.0) + rng.normal(0.0, 0.01, n_runs),
        0.001,
        0.60,
    )

    return pd.DataFrame(
        {
            "batch_size": batch,
            "resource_load": load,
            "base_duration": base_duration,
            "base_waste_rate": base_waste,
            "duration_real": duration,
            "duration_ratio": duration / base_duration,
            "waste_real": waste,
        }
    )


class StageAIEstimator:
    """Dos RandomForest (duracion, merma) con incertidumbre por ensamble."""

    def __init__(
        self,
        n_estimators: int = 80,
        max_depth: int = 10,
        random_state: int = 42,
    ) -> None:
        self._duration_model = RandomForestRegressor(
            n_estimators=n_estimators, max_depth=max_depth, random_state=random_state, n_jobs=-1
        )
        self._waste_model = RandomForestRegressor(
            n_estimators=n_estimators, max_depth=max_depth, random_state=random_state, n_jobs=-1
        )

    def fit(self, data: pd.DataFrame) -> Self:
        missing = set(FEATURES + TARGETS) - set(data.columns)
        if missing:
            raise ValueError(f"Faltan columnas: {sorted(missing)}")
        self._duration_model.fit(
            data.loc[:, DURATION_FEATURES].to_numpy(dtype=float),
            data["duration_ratio"].to_numpy(dtype=float),
        )
        self._waste_model.fit(
            data.loc[:, WASTE_FEATURES].to_numpy(dtype=float),
            data["waste_real"].to_numpy(dtype=float),
        )
        return self

    @classmethod
    def train_default(cls, n_runs: int = 500, seed: int = 42) -> Self:
        return cls(random_state=seed).fit(generate_historical_data(n_runs, seed=seed))

    def predict(
        self,
        batch_size: float,
        resource_load: float,
        base_duration: float,
        base_waste_rate: float,
    ) -> StagePrediction:
        x_dur = np.array([[batch_size, resource_load]], dtype=float)
        x_waste = np.array(
            [[batch_size, resource_load, base_waste_rate]], dtype=float
        )
        ratio_mean, ratio_std = self._predict_with_uncertainty(self._duration_model, x_dur)
        w_mean, w_std = self._predict_with_uncertainty(self._waste_model, x_waste)
        return StagePrediction(
            duration_mean=max(0.0, float(ratio_mean[0]) * base_duration),
            duration_std=float(ratio_std[0]) * base_duration,
            waste_mean=float(np.clip(w_mean[0], 0.0, 0.95)),
            waste_std=float(w_std[0]),
        )

    def predict_stage(
        self, stage: ProcessStage, batch_size: float, resource_load: float
    ) -> StagePrediction:
        return self.predict(batch_size, resource_load, stage.base_duration, stage.base_waste_rate)

    @staticmethod
    def _predict_with_uncertainty(
        model: RandomForestRegressor, x: np.ndarray
    ) -> tuple[np.ndarray, np.ndarray]:
        tree_preds = np.stack([tree.predict(x) for tree in model.estimators_])
        mean = tree_preds.mean(axis=0)
        std = tree_preds.std(axis=0, ddof=1) if tree_preds.shape[0] > 1 else np.zeros_like(mean)
        return mean, std
