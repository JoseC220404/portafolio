"""Isolation Forest no supervisado y umbral por presupuesto de alertas.

El modelo se ajusta **solo con ``X_train``**; las etiquetas de evaluación nunca
entran en la matriz ni en el entrenamiento. El umbral no usa ``contamination``:
se fija como el cuantil ``1 - budget`` de los scores de train, de modo que el
operador decide cuántas alertas por día puede revisar y el ranking no cambia.

``score = -IsolationForest.score_samples(X)``: mayor ⇒ más anómalo. Los scores
no están calibrados como probabilidad; se usan como ranking.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import RobustScaler

from .dataset import PreparedDataset
from .split import SplitBounds

DEFAULT_ALERT_BUDGET = 0.005  # top 0.5 % de ventanas de train ⇒ ~99.5 % cuantil
DEFAULT_N_ESTIMATORS = 200
DEFAULT_MAX_SAMPLES = 256
DEFAULT_RANDOM_STATE = 42


@dataclass(frozen=True)
class AnomalyModel:
    """Modelo entrenado con todo lo necesario para inferir sin reentrenar."""

    level: str
    feature_cols: tuple[str, ...]
    model: IsolationForest
    scaler: RobustScaler
    threshold: float
    alert_budget: float
    bounds: SplitBounds
    train_size: int
    random_state: int
    score_stats: dict[str, float]


def threshold_for_budget(scores: np.ndarray, budget: float) -> float:
    """Cuantil ``1 - budget`` de los scores de train (mayor ⇒ más anómalo)."""
    values = np.asarray(scores, dtype=np.float64)
    if values.ndim != 1 or values.size == 0:
        raise ValueError("scores debe ser un vector no vacío")
    if not np.isfinite(values).all():
        raise ValueError("scores contiene valores no finitos")
    if not 0 < budget < 1:
        raise ValueError("budget debe estar en (0, 1)")
    return float(np.quantile(values, 1.0 - budget))


def anomaly_scores(model: IsolationForest, X: np.ndarray) -> np.ndarray:
    """Score de anomalía ordenable: ``-score_samples`` (mayor = más anómalo)."""
    return -np.asarray(model.score_samples(X), dtype=np.float64)


def train_anomaly_model(
    prepared: PreparedDataset,
    level: str = "entity",
    budget: float = DEFAULT_ALERT_BUDGET,
    random_state: int = DEFAULT_RANDOM_STATE,
    n_estimators: int = DEFAULT_N_ESTIMATORS,
    max_samples: int = DEFAULT_MAX_SAMPLES,
) -> AnomalyModel:
    """Ajusta Isolation Forest con train y fija el umbral por presupuesto.

    ``contamination="auto"`` deja que sklearn calcule ``offset_``; no se usa para
    alertar. El umbral se obtiene de los scores de train con ``1 - budget``.
    """
    if prepared.X_train.ndim != 2 or len(prepared.X_train) == 0:
        raise ValueError("X_train vacío")
    if not 0 < budget < 1:
        raise ValueError("budget debe estar en (0, 1)")

    model = IsolationForest(
        n_estimators=n_estimators,
        max_samples=max_samples,
        contamination="auto",
        random_state=random_state,
    )
    model.fit(prepared.X_train)

    train_scores = anomaly_scores(model, prepared.X_train)
    threshold = threshold_for_budget(train_scores, budget)

    return AnomalyModel(
        level=level,
        feature_cols=tuple(prepared.feature_cols),
        model=model,
        scaler=prepared.scaler,
        threshold=threshold,
        alert_budget=budget,
        bounds=prepared.bounds,
        train_size=len(prepared.X_train),
        random_state=random_state,
        score_stats={
            "min": float(np.min(train_scores)),
            "median": float(np.median(train_scores)),
            "mean": float(np.mean(train_scores)),
            "max": float(np.max(train_scores)),
        },
    )


def scores_for_prepared(
    anomaly_model: AnomalyModel, prepared: PreparedDataset
) -> dict[str, np.ndarray]:
    """Scores por split usando las matrices ya escaladas."""
    return {
        "train": anomaly_scores(anomaly_model.model, prepared.X_train),
        "val": anomaly_scores(anomaly_model.model, prepared.X_val),
        "test": anomaly_scores(anomaly_model.model, prepared.X_test),
    }


def score_frame(anomaly_model: AnomalyModel, frame: Any) -> np.ndarray:
    """Puntúa un DataFrame con features crudas aplicando el scaler de train."""
    missing = set(anomaly_model.feature_cols) - set(frame.columns)
    if missing:
        raise ValueError(f"faltan features: {sorted(missing)}")
    raw = frame.loc[:, list(anomaly_model.feature_cols)].to_numpy(dtype=np.float64)
    if not np.isfinite(raw).all():
        raise ValueError("features no finitas")
    return anomaly_scores(anomaly_model.model, anomaly_model.scaler.transform(raw))


def alert_mask(scores: np.ndarray, threshold: float) -> np.ndarray:
    return np.asarray(scores, dtype=np.float64) >= threshold


def save_artifact(anomaly_model: AnomalyModel, path: str | Path) -> Path:
    """Persiste modelo + scaler + contrato de features en un único joblib."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(anomaly_model, target, compress=3)
    return target


def load_artifact(path: str | Path) -> AnomalyModel:
    loaded = joblib.load(Path(path))
    if not isinstance(loaded, AnomalyModel):
        raise TypeError(f"artefacto inesperado en {path}: {type(loaded)!r}")
    return loaded


def artifact_metadata(
    anomaly_model: AnomalyModel, sizes: dict[str, int] | None = None
) -> dict[str, Any]:
    """Metadatos JSON-serializables del artefacto (sin arrays grandes)."""
    bounds = anomaly_model.bounds
    payload: dict[str, Any] = {
        "level": anomaly_model.level,
        "feature_cols": list(anomaly_model.feature_cols),
        "n_features": len(anomaly_model.feature_cols),
        "threshold": anomaly_model.threshold,
        "alert_budget": anomaly_model.alert_budget,
        "train_size": anomaly_model.train_size,
        "random_state": anomaly_model.random_state,
        "score_stats_train": anomaly_model.score_stats,
        "model": {
            "class": type(anomaly_model.model).__name__,
            "n_estimators": int(anomaly_model.model.n_estimators),
            "max_samples": int(anomaly_model.model.max_samples),
            "contamination": anomaly_model.model.contamination,
        },
        "bounds": {
            "train_end": bounds.train_end.isoformat(),
            "val_end": bounds.val_end.isoformat(),
        },
    }
    if sizes is not None:
        payload["sizes"] = dict(sizes)
    return payload
