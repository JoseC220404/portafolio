"""Explicabilidad mínima: caída del score al resetear una feature.

Para una ventana se calcula su score y, feature a feature, se sustituye el valor
por la mediana de train (referencia 0 en el espacio escalado). La contribución es
``score_original - score_perturbado``: positiva ⇒ esa feature empujaba la ventana
hacia "anómala". No es SHAP exacto, pero es determinista y auditable.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np
import pandas as pd

from .dataset import PreparedDataset
from .evaluate import split_masks
from .model import AnomalyModel, anomaly_scores, scores_for_prepared


def feature_contributions(
    anomaly_model: AnomalyModel,
    raw_row: Sequence[float] | pd.Series,
    top_n: int = 3,
) -> list[dict[str, Any]]:
    """Contribución por perturbación de una ventana (features crudas)."""
    names = anomaly_model.feature_cols
    values = np.asarray(raw_row, dtype=np.float64).reshape(-1)
    if len(values) != len(names):
        raise ValueError(f"se esperaban {len(names)} features, llegaron {len(values)}")
    if not np.isfinite(values).all():
        raise ValueError("la fila contiene valores no finitos")
    if top_n < 1:
        raise ValueError("top_n debe ser >= 1")

    scaled = anomaly_model.scaler.transform(values.reshape(1, -1))[0]
    base = float(anomaly_scores(anomaly_model.model, scaled.reshape(1, -1))[0])

    perturbed = np.tile(scaled, (len(names), 1))
    np.fill_diagonal(perturbed, 0.0)  # mediana de train en espacio escalado
    perturbed_scores = anomaly_scores(anomaly_model.model, perturbed)
    contributions = base - perturbed_scores

    reference = np.asarray(anomaly_model.scaler.center_, dtype=np.float64)
    rows = [
        {
            "feature": name,
            "contribution": float(contributions[index]),
            "value": float(values[index]),
            "reference": float(reference[index]),
        }
        for index, name in enumerate(names)
    ]
    rows.sort(key=lambda item: (-item["contribution"], item["feature"]))
    return rows[:top_n]


def explain_top_anomalies(
    anomaly_model: AnomalyModel,
    prepared: PreparedDataset,
    split: str = "test",
    top_n: int = 20,
    features_per_window: int = 3,
) -> list[dict[str, Any]]:
    """Top-``n`` ventanas por score con sus features explicativas y ground truth."""
    if split not in ("train", "val", "test"):
        raise ValueError(f"split inválido: {split}")
    mask = split_masks(prepared)[split]
    labeled = prepared.labeled.loc[mask].reset_index(drop=True)
    scores = scores_for_prepared(anomaly_model, prepared)[split]
    order = np.argsort(-scores, kind="stable")[:top_n]

    rows: list[dict[str, Any]] = []
    for index in order:
        row = labeled.iloc[index]
        contributions = feature_contributions(
            anomaly_model,
            row.loc[list(anomaly_model.feature_cols)].to_numpy(dtype=np.float64),
            top_n=features_per_window,
        )
        rows.append(
            {
                "window_id": str(row["window_id"]),
                "window_start": pd.Timestamp(row["window_start"]).isoformat(),
                "entity": str(row["entity"]),
                "score": float(scores[index]),
                "is_alert": bool(scores[index] >= anomaly_model.threshold),
                "is_anomalous": bool(row["is_anomalous"]),
                "injected_kinds": str(row["injected_kinds"]),
                "top_features": contributions,
            }
        )
    return rows
