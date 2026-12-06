import numpy as np
import pandas as pd
import pytest

from ml import (
    baseline_scores,
    detection_latency,
    evaluate_scores,
    explain_top_anomalies,
    feature_contributions,
    jaccard_index,
    precision_at_k,
    scores_for_prepared,
    split_masks,
    stability_across_seeds,
    threshold_sweep,
)


def test_baseline_ewma_sin_fuga(prepared_entity):
    labeled = prepared_entity.labeled
    original = baseline_scores(labeled)
    assert np.isfinite(original).all()
    assert (original >= 0).all()

    cutoff = labeled["window_start"].quantile(0.8)
    perturbed = labeled.copy()
    future = perturbed["window_start"] >= cutoff
    perturbed.loc[future, "n_requests"] *= 1_000
    changed = baseline_scores(perturbed)

    past = (labeled["window_start"] < cutoff).to_numpy()
    np.testing.assert_allclose(original[past], changed[past])


def test_metricas_en_rango(trained_entity, prepared_entity):
    masks = split_masks(prepared_entity)
    scores = scores_for_prepared(trained_entity, prepared_entity)["test"]
    timestamps = prepared_entity.labeled.loc[masks["test"], "window_start"]
    metrics = evaluate_scores(
        scores,
        prepared_entity.y_test,
        trained_entity.threshold,
        timestamps=timestamps,
    )
    for name in ("recall", "precision", "f1", "alert_rate"):
        value = metrics[name]
        assert value is None or 0.0 <= value <= 1.0
    assert metrics["fpr_per_1000"] is None or metrics["fpr_per_1000"] >= 0
    assert metrics["alerts_per_day"] is None or metrics["alerts_per_day"] >= 0
    assert metrics["roc_auc"] is None or 0.0 <= metrics["roc_auc"] <= 1.0
    assert metrics["n"] == len(prepared_entity.y_test)
    assert metrics["tp"] + metrics["fn"] == metrics["n_positive"]


def test_precision_at_k_y_jaccard():
    scores = np.array([0.9, 0.8, 0.7, 0.1, 0.2])
    labels = np.array([True, True, False, False, False])
    assert precision_at_k(scores, labels, 2) == 1.0
    assert precision_at_k(scores, labels, 3) == pytest.approx(2 / 3)
    assert precision_at_k(scores, labels, 99) is None
    with pytest.raises(ValueError, match="k"):
        precision_at_k(scores, labels, 0)

    assert jaccard_index([1, 2, 3], [2, 3, 4]) == pytest.approx(0.5)
    assert jaccard_index([], []) == 1.0


def test_metricas_calculo_exacto():
    scores = np.array([0.9, 0.8, 0.7, 0.1, 0.2])
    labels = np.array([True, True, False, False, False])
    timestamps = pd.Series(pd.date_range("2026-01-01", periods=5, freq="60s"))
    metrics = evaluate_scores(scores, labels, threshold=0.7, timestamps=timestamps)
    assert metrics["n_alerts"] == 3
    assert metrics["tp"] == 2
    assert metrics["fp"] == 1
    assert metrics["recall"] == 1.0
    assert metrics["precision"] == pytest.approx(2 / 3)
    assert metrics["fpr_per_1000"] == pytest.approx(1_000 / 3)
    assert metrics["roc_auc"] == 1.0
    assert metrics["alerts_per_day"] > 0


def test_threshold_sweep_monotono():
    rng = np.random.default_rng(1)
    train_scores = rng.normal(size=2_000)
    scores = rng.normal(size=500)
    labels = scores > 1.0
    rows = threshold_sweep(
        train_scores, scores, labels, budgets=(0.01, 0.02, 0.05, 0.1)
    )
    thresholds = [row["threshold"] for row in rows]
    recalls = [row["recall"] for row in rows]
    assert thresholds == sorted(thresholds, reverse=True)
    assert recalls == sorted(recalls)
    assert all(0 <= row["budget"] < 1 for row in rows)


def test_latencia_deteccion_sintetica():
    starts = pd.date_range("2026-01-01T00:00:00", periods=5, freq="60s")
    labeled = pd.DataFrame(
        {
            "window_start": starts,
            "is_anomalous": [True, True, False, False, False],
            "injected_kinds": ["path_scan", "path_scan", "", "", ""],
        }
    )
    scores = np.array([0.1, 0.9, 0.2, 0.2, 0.2])
    rows = detection_latency(
        labeled,
        scores,
        threshold=0.5,
        scenarios=[
            {
                "kind": "path_scan",
                "start": starts[0],
                "end": starts[1],
            }
        ],
    )
    assert len(rows) == 1
    assert rows[0]["alerted"] is True
    assert rows[0]["latency_windows"] == 1.0
    assert rows[0]["injected_windows"] == 2
    assert rows[0]["scenario_recall"] == 0.5

    derived = detection_latency(labeled, scores, threshold=0.5)
    assert derived[0]["kind"] == "path_scan"
    assert derived[0]["start"] == starts[0].isoformat()


def test_estabilidad_entre_semillas(prepared_entity):
    result = stability_across_seeds(
        prepared_entity, split="test", k=20, seeds=(0, 1), budget=0.01
    )
    assert result["pairs"] == 1
    assert 0.0 <= result["min_jaccard"] <= result["mean_jaccard"] <= 1.0
    assert result["max_jaccard"] <= 1.0


def test_explicabilidad_features_validas(trained_entity, prepared_entity):
    masks = split_masks(prepared_entity)
    test_rows = prepared_entity.labeled.loc[masks["test"]].reset_index(drop=True)
    scores = scores_for_prepared(trained_entity, prepared_entity)["test"]
    top_index = int(np.argmax(scores))
    row = test_rows.iloc[top_index]

    contributions = feature_contributions(
        trained_entity,
        row.loc[list(trained_entity.feature_cols)].to_numpy(dtype=float),
        top_n=3,
    )
    assert len(contributions) == 3
    assert [item["contribution"] for item in contributions] == sorted(
        [item["contribution"] for item in contributions], reverse=True
    )
    assert all(
        item["feature"] in trained_entity.feature_cols for item in contributions
    )
    assert all(np.isfinite(item["contribution"]) for item in contributions)


def test_top_anomalias_explicadas(trained_entity, prepared_entity):
    rows = explain_top_anomalies(
        trained_entity, prepared_entity, split="test", top_n=5
    )
    assert len(rows) == 5
    assert rows[0]["score"] >= rows[-1]["score"]
    assert all("top_features" in row for row in rows)
    assert all(len(row["top_features"]) == 3 for row in rows)
    assert all("window_id" in row and "is_anomalous" in row for row in rows)
