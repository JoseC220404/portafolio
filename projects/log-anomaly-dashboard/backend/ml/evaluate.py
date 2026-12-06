"""Evaluación con ground truth sintético, estabilidad y latencia.

Las etiquetas (``is_anomalous``, ``injected_kinds``) se usan **solo aquí**. El
modelo y el umbral no las ven. Métricas principales: recall de ventanas
inyectadas, precision@k, FPR por 1 000 ventanas y latencia por escenario.
ROC-AUC se reporta como diagnóstico, no como métrica de despliegue.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from .baseline import baseline_scores
from .dataset import PreparedDataset
from .model import (
    AnomalyModel,
    alert_mask,
    scores_for_prepared,
    threshold_for_budget,
    train_anomaly_model,
)

SPLITS: tuple[str, ...] = ("train", "val", "test")


def split_masks(prepared: PreparedDataset) -> dict[str, np.ndarray]:
    return {
        name: (prepared.labeled["split"] == name).to_numpy()
        for name in SPLITS
    }


def precision_at_k(scores: np.ndarray, labels: np.ndarray, k: int) -> float | None:
    values = np.asarray(scores, dtype=np.float64)
    truth = np.asarray(labels, dtype=bool)
    if k <= 0:
        raise ValueError("k debe ser > 0")
    if len(values) != len(truth):
        raise ValueError("scores y labels deben tener la misma longitud")
    if k > len(values):
        return None
    top = np.argsort(-values, kind="stable")[:k]
    return float(truth[top].mean())


def evaluate_scores(
    scores: np.ndarray,
    labels: np.ndarray,
    threshold: float,
    timestamps: pd.Series | None = None,
    k_values: Sequence[int] = (10, 20, 50),
    span_days: float | None = None,
) -> dict[str, Any]:
    """Métricas de ranking y de alerta para un vector de scores."""
    values = np.asarray(scores, dtype=np.float64)
    truth = np.asarray(labels, dtype=bool)
    if values.ndim != 1 or values.size == 0:
        raise ValueError("scores debe ser un vector no vacío")
    if len(values) != len(truth):
        raise ValueError("scores y labels deben tener la misma longitud")
    if not np.isfinite(values).all():
        raise ValueError("scores contiene valores no finitos")
    if not np.isfinite(threshold):
        raise ValueError("threshold no finito")

    alerts = alert_mask(values, threshold)
    positives = int(truth.sum())
    negatives = int(len(truth) - positives)
    tp = int(np.sum(alerts & truth))
    fp = int(np.sum(alerts & ~truth))
    fn = int(np.sum(~alerts & truth))

    recall = tp / positives if positives else None
    precision = tp / int(alerts.sum()) if alerts.any() else 0.0
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall > 0 and recall is not None
        else 0.0
    )
    fpr_per_1000 = fp / negatives * 1_000 if negatives else None
    auc = (
        float(roc_auc_score(truth, values))
        if 0 < positives < len(truth)
        else None
    )

    if span_days is None and timestamps is not None:
        starts = pd.to_datetime(pd.Series(timestamps))
        span = (starts.max() - starts.min()).total_seconds() / 86_400
        span_days = max(span, 60 / 86_400)  # al menos una ventana
    alerts_per_day = (
        float(alerts.sum()) / span_days if span_days and span_days > 0 else None
    )

    return {
        "n": len(values),
        "n_positive": positives,
        "n_negative": negatives,
        "n_alerts": int(alerts.sum()),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "recall": recall,
        "precision": precision,
        "f1": f1,
        "fpr_per_1000": fpr_per_1000,
        "alert_rate": float(alerts.mean()),
        "alerts_per_day": alerts_per_day,
        "threshold": float(threshold),
        "roc_auc": auc,
        "precision_at": {
            str(k): precision_at_k(values, truth, k)
            for k in k_values
            if k <= len(values)
        },
    }


def evaluate_prepared(
    anomaly_model: AnomalyModel,
    prepared: PreparedDataset,
    baseline: np.ndarray | None = None,
    baseline_threshold: float | None = None,
    k_values: Sequence[int] = (10, 20, 50),
) -> dict[str, Any]:
    """Compara IF y baseline EWMA por split con el mismo presupuesto de alertas."""
    if baseline is None:
        baseline = baseline_scores(prepared.labeled)
    baseline = np.asarray(baseline, dtype=np.float64)
    if len(baseline) != len(prepared.labeled):
        raise ValueError("baseline debe tener una fila por ventana etiquetada")

    masks = split_masks(prepared)
    scores = scores_for_prepared(anomaly_model, prepared)
    labels = {
        "train": prepared.y_train,
        "val": prepared.y_val,
        "test": prepared.y_test,
    }
    if baseline_threshold is None:
        baseline_threshold = threshold_for_budget(
            baseline[masks["train"]], anomaly_model.alert_budget
        )

    result: dict[str, Any] = {
        "iforest_threshold": anomaly_model.threshold,
        "baseline_threshold": float(baseline_threshold),
        "splits": {},
    }
    for split in SPLITS:
        mask = masks[split]
        timestamps = prepared.labeled.loc[mask, "window_start"]
        result["splits"][split] = {
            "iforest": evaluate_scores(
                scores[split],
                labels[split],
                anomaly_model.threshold,
                timestamps=timestamps,
                k_values=k_values,
            ),
            "baseline_ewma": evaluate_scores(
                baseline[mask],
                labels[split],
                float(baseline_threshold),
                timestamps=timestamps,
                k_values=k_values,
            ),
        }
    return result


def threshold_sweep(
    train_scores: np.ndarray,
    scores: np.ndarray,
    labels: np.ndarray,
    budgets: Sequence[float] = (0.001, 0.005, 0.01, 0.02, 0.03, 0.05),
    timestamps: pd.Series | None = None,
) -> list[dict[str, Any]]:
    """Recall/precisión al mover el presupuesto (siempre calibrado en train).

    Es un diagnóstico de transferencia del umbral, no un ajuste contra test:
    ninguna etiqueta participa en la elección del umbral.
    """
    train_values = np.asarray(train_scores, dtype=np.float64)
    values = np.asarray(scores, dtype=np.float64)
    truth = np.asarray(labels, dtype=bool)
    rows: list[dict[str, Any]] = []
    for budget in budgets:
        threshold = threshold_for_budget(train_values, float(budget))
        metrics = evaluate_scores(
            values,
            truth,
            threshold,
            timestamps=timestamps,
            k_values=(10,),
        )
        rows.append(
            {
                "budget": float(budget),
                "threshold": threshold,
                "n_alerts": metrics["n_alerts"],
                "recall": metrics["recall"],
                "precision": metrics["precision"],
                "fpr_per_1000": metrics["fpr_per_1000"],
                "alerts_per_day": metrics["alerts_per_day"],
                "precision_at_10": metrics["precision_at"].get("10"),
            }
        )
    return rows


def jaccard_index(first: Iterable[Any], second: Iterable[Any]) -> float:
    a, b = set(first), set(second)
    union = a | b
    return 1.0 if not union else len(a & b) / len(union)


def top_k_ids(
    scores: np.ndarray, ids: np.ndarray, k: int
) -> set[Any]:
    if k <= 0:
        raise ValueError("k debe ser > 0")
    order = np.argsort(-np.asarray(scores, dtype=np.float64), kind="stable")[:k]
    return set(np.asarray(ids)[order])


def stability_across_seeds(
    prepared: PreparedDataset,
    split: str = "test",
    k: int = 50,
    seeds: Sequence[int] = (0, 1, 2, 3, 4),
    budget: float = 0.005,
) -> dict[str, Any]:
    """Jaccard del top-k entre modelos entrenados con semillas distintas."""
    if split not in SPLITS:
        raise ValueError(f"split inválido: {split}")
    mask = split_masks(prepared)[split]
    ids = prepared.labeled.loc[mask, "window_id"].to_numpy()
    sets: list[set[Any]] = []
    for seed in seeds:
        model = train_anomaly_model(
            prepared, budget=budget, random_state=int(seed)
        )
        scores = scores_for_prepared(model, prepared)[split]
        sets.append(top_k_ids(scores, ids, k))

    pairs = [
        jaccard_index(sets[i], sets[j])
        for i in range(len(sets))
        for j in range(i + 1, len(sets))
    ]
    return {
        "split": split,
        "k": k,
        "seeds": list(seeds),
        "pairs": len(pairs),
        "mean_jaccard": float(np.mean(pairs)) if pairs else 1.0,
        "min_jaccard": float(np.min(pairs)) if pairs else 1.0,
        "max_jaccard": float(np.max(pairs)) if pairs else 1.0,
    }


def stability_across_budgets(
    train_scores: np.ndarray,
    scores: np.ndarray,
    ids: np.ndarray,
    budgets: Sequence[float] = (0.001, 0.005, 0.01, 0.05),
) -> dict[str, Any]:
    """Jaccard entre conjuntos de alerta al mover el presupuesto (no el ranking)."""
    train_values = np.asarray(train_scores, dtype=np.float64)
    values = np.asarray(scores, dtype=np.float64)
    identifiers = np.asarray(ids)
    sets: dict[str, set[Any]] = {}
    for budget in budgets:
        threshold = threshold_for_budget(train_values, float(budget))
        sets[f"{budget:.4f}"] = set(identifiers[alert_mask(values, threshold)])

    keys = list(sets)
    pairwise = {
        f"{a}|{b}": jaccard_index(sets[a], sets[b])
        for i, a in enumerate(keys)
        for b in keys[i + 1 :]
    }
    return {
        "budgets": [float(b) for b in budgets],
        "sizes": {key: len(value) for key, value in sets.items()},
        "pairwise_jaccard": pairwise,
    }


def _scenario_spans(
    labeled: pd.DataFrame, scenarios: Sequence[dict[str, Any]] | None
) -> list[dict[str, Any]]:
    if scenarios is not None:
        spans = []
        for item in scenarios:
            start = pd.Timestamp(item["start"])
            end = pd.Timestamp(item.get("end", item["start"]))
            spans.append({"kind": str(item["kind"]), "start": start, "end": end})
        return spans

    exploded = labeled.loc[
        labeled["is_anomalous"], ["window_start", "injected_kinds"]
    ].copy()
    exploded["kind"] = exploded["injected_kinds"].str.split(",")
    exploded = exploded.explode("kind")
    exploded = exploded[exploded["kind"].astype(str).str.len() > 0]
    grouped = exploded.groupby("kind", sort=True)["window_start"]
    return [
        {"kind": str(kind), "start": row["min"], "end": row["max"]}
        for kind, row in grouped.agg(["min", "max"]).iterrows()
    ]


def detection_latency(
    labeled: pd.DataFrame,
    scores: np.ndarray,
    threshold: float,
    scenarios: Sequence[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Minutos desde el inicio de cada escenario hasta su primera alerta."""
    values = np.asarray(scores, dtype=np.float64)
    if len(values) != len(labeled):
        raise ValueError("scores debe tener una fila por ventana")

    alerts = alert_mask(values, threshold)
    result: list[dict[str, Any]] = []
    for span in _scenario_spans(labeled, scenarios):
        start, end = span["start"], span["end"]
        in_window = (labeled["window_start"] >= start) & (
            labeled["window_start"] <= end
        )
        injected = in_window & (
            labeled["injected_kinds"].astype(str).str.split(",").apply(
                lambda kinds, kind=span["kind"]: kind in kinds
            )
        )
        alerted = in_window & alerts
        first_alert = (
            labeled.loc[alerted, "window_start"].min()
            if alerted.any()
            else pd.NaT
        )
        detected_at_start = bool(alerted.any())
        latency = (
            (first_alert - start).total_seconds() / 60
            if pd.notna(first_alert)
            else None
        )
        result.append(
            {
                "kind": span["kind"],
                "start": start.isoformat(),
                "end": end.isoformat(),
                "injected_windows": int(injected.sum()),
                "detected_injected_windows": int((injected & alerts).sum()),
                "scenario_recall": (
                    float((injected & alerts).sum() / injected.sum())
                    if injected.any()
                    else None
                ),
                "alerted": detected_at_start,
                "first_alert": (
                    first_alert.isoformat() if pd.notna(first_alert) else None
                ),
                "latency_windows": latency,
            }
        )
    return result
