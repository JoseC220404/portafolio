import numpy as np
import pytest

from ml import (
    ENTITY_FEATURES,
    EVAL_COLUMNS,
    METADATA_COLUMNS,
    anomaly_scores,
    artifact_metadata,
    load_artifact,
    save_artifact,
    scores_for_prepared,
    threshold_for_budget,
    train_anomaly_model,
)


def test_umbral_monotonico_y_presupuesto():
    rng = np.random.default_rng(0)
    scores = rng.normal(size=10_000)
    thresholds = [
        threshold_for_budget(scores, budget) for budget in (0.001, 0.005, 0.01, 0.05)
    ]
    assert thresholds == sorted(thresholds, reverse=True)

    for budget in (0.01, 0.05):
        threshold = threshold_for_budget(scores, budget)
        alert_rate = float(np.mean(scores >= threshold))
        assert abs(alert_rate - budget) < 0.002


def test_umbral_valida_entradas():
    with pytest.raises(ValueError, match="budget"):
        threshold_for_budget(np.array([1.0, 2.0]), budget=0.0)
    with pytest.raises(ValueError, match="budget"):
        threshold_for_budget(np.array([1.0, 2.0]), budget=1.0)
    with pytest.raises(ValueError, match="no vacío"):
        threshold_for_budget(np.array([]), budget=0.01)
    with pytest.raises(ValueError, match="finitos"):
        threshold_for_budget(np.array([1.0, np.nan]), budget=0.01)


def test_modelo_determinista(prepared_entity):
    first = train_anomaly_model(prepared_entity, random_state=7)
    second = train_anomaly_model(prepared_entity, random_state=7)
    assert first.threshold == second.threshold
    first_scores = scores_for_prepared(first, prepared_entity)
    second_scores = scores_for_prepared(second, prepared_entity)
    for split in ("train", "val", "test"):
        np.testing.assert_allclose(first_scores[split], second_scores[split])


def test_artefacto_cargable(trained_entity, prepared_entity, tmp_path):
    path = save_artifact(trained_entity, tmp_path / "entity.joblib")
    loaded = load_artifact(path)
    assert loaded.feature_cols == trained_entity.feature_cols
    assert loaded.threshold == trained_entity.threshold
    assert loaded.alert_budget == trained_entity.alert_budget

    original = scores_for_prepared(trained_entity, prepared_entity)["test"]
    restored = scores_for_prepared(loaded, prepared_entity)["test"]
    np.testing.assert_allclose(original, restored)

    metadata = artifact_metadata(loaded, prepared_entity.sizes)
    assert metadata["feature_cols"] == list(ENTITY_FEATURES)
    assert metadata["sizes"] == prepared_entity.sizes


def test_artefacto_inesperado(tmp_path):
    import joblib

    path = tmp_path / "otro.joblib"
    joblib.dump({"no": "es-un-modelo"}, path)
    with pytest.raises(TypeError, match="artefacto inesperado"):
        load_artifact(path)


def test_features_sin_etiquetas(trained_entity):
    cols = set(trained_entity.feature_cols)
    assert cols == set(ENTITY_FEATURES)
    assert not cols & set(EVAL_COLUMNS)
    assert not cols & set(METADATA_COLUMNS)
    assert "is_anomalous" not in cols
    assert "injected_kinds" not in cols


def test_threshold_calibrado_con_train(trained_entity, prepared_entity):
    train_scores = anomaly_scores(
        trained_entity.model, prepared_entity.X_train
    )
    expected = threshold_for_budget(
        train_scores, trained_entity.alert_budget
    )
    assert trained_entity.threshold == pytest.approx(expected)
    alert_rate = float(np.mean(train_scores >= trained_entity.threshold))
    assert abs(alert_rate - trained_entity.alert_budget) < 0.002
