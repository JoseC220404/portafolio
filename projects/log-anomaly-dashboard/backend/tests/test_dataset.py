import numpy as np
import pandas as pd
import pytest

from ml import (
    ENTITY_FEATURES,
    GLOBAL_FEATURES,
    SplitBounds,
    prepare_dataset,
    temporal_bounds,
)


@pytest.fixture(scope="module")
def prepared(entity_set):
    return prepare_dataset(entity_set.features)


def test_split_temporal_sin_solape(prepared):
    labeled = prepared.labeled
    assert set(labeled["split"]) == {"train", "val", "test"}
    assert prepared.sizes["train"] + prepared.sizes["val"] + prepared.sizes["test"] == len(labeled)

    bounds = {
        name: labeled.loc[labeled["split"] == name, "window_start"]
        for name in ("train", "val", "test")
    }
    assert bounds["train"].max() < bounds["val"].min()
    assert bounds["val"].max() < bounds["test"].min()
    assert bounds["train"].min() >= labeled["window_start"].min()


def test_matrices_y_etiquetas_coherentes(prepared):
    n_features = len(prepared.feature_cols)
    assert prepared.X_train.shape == (prepared.sizes["train"], n_features)
    assert prepared.X_val.shape == (prepared.sizes["val"], n_features)
    assert prepared.X_test.shape == (prepared.sizes["test"], n_features)
    assert prepared.y_train.dtype == bool
    for matrix in (prepared.X_train, prepared.X_val, prepared.X_test):
        assert np.isfinite(matrix).all()


def test_scaler_solo_con_train(prepared, entity_set):
    train_mask = prepared.labeled["split"] == "train"
    raw_train = prepared.labeled.loc[train_mask, list(prepared.feature_cols)].to_numpy(
        dtype=float
    )
    np.testing.assert_allclose(prepared.scaler.center_, np.median(raw_train, axis=0))

    # Perturbar SOLO test no debe cambiar el escalador.
    bounds = prepared.bounds
    perturbed = entity_set.features.copy()
    test_mask = bounds.assign(perturbed["window_start"]) == "test"
    perturbed.loc[test_mask, "n_requests"] += 1_000.0
    other = prepare_dataset(perturbed, bounds=bounds)
    np.testing.assert_allclose(other.scaler.center_, prepared.scaler.center_)
    np.testing.assert_allclose(other.scaler.scale_, prepared.scaler.scale_)


def test_orden_de_features_es_contrato(prepared):
    assert prepared.feature_cols == ENTITY_FEATURES
    raw = prepared.labeled.loc[
        prepared.labeled["split"] == "train", list(ENTITY_FEATURES)
    ].to_numpy(dtype=float)
    scaled = prepared.scaler.transform(raw)
    np.testing.assert_allclose(prepared.X_train, scaled)


def test_features_prohibidas_o_inexistentes(entity_set):
    with pytest.raises(ValueError, match="no permitidas"):
        prepare_dataset(entity_set.features, feature_cols=("is_anomalous",))
    with pytest.raises(ValueError, match="faltan features"):
        prepare_dataset(entity_set.features, feature_cols=("no_existe",))
    with pytest.raises(ValueError, match="vacío"):
        prepare_dataset(entity_set.features, feature_cols=())


def test_bounds_personalizados_y_validaciones(entity_set):
    features = entity_set.features
    with pytest.raises(ValueError, match="train_ratio"):
        temporal_bounds(features["window_start"], train_ratio=1.2)
    with pytest.raises(ValueError, match="train_ratio \\+ val_ratio"):
        temporal_bounds(features["window_start"], train_ratio=0.9, val_ratio=0.2)

    single = pd.Series(pd.to_datetime(["2026-01-01T00:00:00"]))
    with pytest.raises(ValueError, match="dos ventanas"):
        temporal_bounds(single)

    start = features["window_start"].min()
    with pytest.raises(ValueError):
        SplitBounds(train_end=start, val_end=start)

    bounds = SplitBounds(
        train_end=pd.Timestamp("2026-01-07T00:00:00"),
        val_end=pd.Timestamp("2026-01-10T00:00:00"),
    )
    custom = prepare_dataset(features, bounds=bounds)
    assert custom.sizes["train"] > 0
    assert custom.sizes["test"] > 0


def test_preparar_global(global_set):
    prepared = prepare_dataset(
        global_set.features, feature_cols=GLOBAL_FEATURES
    )
    assert prepared.feature_cols == GLOBAL_FEATURES
    assert prepared.sizes["test"] > 0
    assert prepared.y_test.sum() > 0
