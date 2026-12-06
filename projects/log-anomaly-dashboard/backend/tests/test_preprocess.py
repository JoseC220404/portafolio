from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from ml import (
    ENTITY_FEATURES,
    EVAL_COLUMNS,
    GLOBAL_FEATURES,
    METADATA_COLUMNS,
    build_entity_windows,
    build_global_windows,
)


def _log(
    request_id: str,
    timestamp: datetime,
    ip: str,
    *,
    status: int = 200,
    path: str = "/",
    method: str = "GET",
    scenario: str = "",
    injected: bool = False,
) -> dict:
    return {
        "request_id": request_id,
        "timestamp": timestamp,
        "ip": ip,
        "method": method,
        "path": path,
        "status": status,
        "latency_ms": 50.0,
        "bytes": 1_000,
        "user_agent": "UA-test",
        "scenario": scenario,
        "is_injected_anomaly": injected,
    }


def _small_logs(requests_per_window: tuple[int, int, int]) -> pd.DataFrame:
    start = datetime(2026, 1, 1, 10, 0)
    rows = []
    counter = 0
    for window, count in enumerate(requests_per_window):
        for _ in range(count):
            counter += 1
            rows.append(
                _log(
                    f"req-{counter:03d}",
                    start + timedelta(minutes=window, seconds=2 * counter),
                    "192.0.2.10",
                )
            )
    return pd.DataFrame(rows)


def test_esquema_y_separacion_de_etiquetas(entity_set, global_set):
    for result, expected_features in (
        (entity_set, ENTITY_FEATURES),
        (global_set, GLOBAL_FEATURES),
    ):
        assert result.feature_cols == expected_features
        assert not set(expected_features) & set(EVAL_COLUMNS)
        assert not set(expected_features) & set(METADATA_COLUMNS)
        assert all(column in result.features for column in METADATA_COLUMNS)
        assert result.features["window_id"].is_unique
        expected_ids = (
            result.features["window_start"].dt.strftime("%Y%m%dT%H%M%S")
            + "|"
            + result.features["entity"].astype(str)
        )
        assert (result.features["window_id"] == expected_ids).all()

    entity = entity_set.features
    assert set(entity["level"]) == {"entity"}
    assert (entity["n_requests"] >= 2).all()
    assert (entity_set.links.groupby("window_id").size() == entity.set_index("window_id")["n_requests"]).all()


def test_features_numericas_finitas(entity_set, global_set):
    for result in (entity_set, global_set):
        matrix = result.features.loc[:, list(result.feature_cols)].to_numpy(dtype=float)
        assert np.isfinite(matrix).all()

    sin = entity_set.features["hour_sin"]
    cos = entity_set.features["hour_cos"]
    np.testing.assert_allclose(sin**2 + cos**2, 1.0)
    assert set(entity_set.features["is_weekend"]) <= {0, 1}


def test_ventanas_coinciden_con_los_logs(dataset, entity_set):
    logs = dataset.logs
    sample = entity_set.features.sample(20, random_state=0)

    for _, window in sample.iterrows():
        start = window["window_start"]
        end = window["window_end"]
        rows = logs[
            (logs["ip"] == window["entity"])
            & (logs["timestamp"] >= start)
            & (logs["timestamp"] < end)
        ]
        assert len(rows) == window["n_requests"]
        assert rows["is_injected_anomaly"].sum() == window["injected_events"]
        assert window["is_anomalous"] == (window["injected_events"] > 0)
        if len(rows):
            assert np.isclose(window["ratio_5xx"], rows["status"].between(500, 599).mean())
            assert np.isclose(window["requests_per_sec"], len(rows) / 60.0)


def test_enlaces_de_trazabilidad(dataset, entity_set):
    logs = dataset.logs
    links = entity_set.links
    assert not links.duplicated().any()
    assert set(links["request_id"]) <= set(logs["request_id"])

    sample = entity_set.features.sample(10, random_state=0)
    for _, window in sample.iterrows():
        linked = links.loc[links["window_id"] == window["window_id"], "request_id"]
        assert len(linked) == window["n_requests"]
        rows = logs[logs["request_id"].isin(linked)]
        assert set(rows["ip"]) == {window["entity"]}
        assert (rows["timestamp"] >= window["window_start"]).all()
        assert (rows["timestamp"] < window["window_end"]).all()


def test_historial_por_ip_no_usa_el_futuro():
    result = build_entity_windows(_small_logs((5, 5, 5)))
    features = result.features.set_index("window_start")
    assert features["ip_prior_windows"].tolist() == [0, 1, 2]
    assert features["ip_prior_requests"].tolist() == [0, 5, 10]
    assert np.allclose(features["ip_rate_ratio"], 1.0)


def test_historial_incluye_ventanas_filtradas():
    # La primera ventana tiene 1 petición (se filtra), pero cuenta como pasado.
    result = build_entity_windows(_small_logs((1, 5)))
    assert len(result.features) == 1
    window = result.features.iloc[0]
    assert window["n_requests"] == 5
    assert window["ip_prior_windows"] == 1
    assert window["ip_prior_requests"] == 1
    assert window["ip_rate_ratio"] == 5.0


def test_ground_truth_ausente_no_rompe_el_pipeline():
    logs = _small_logs((5, 5)).drop(columns=["scenario", "is_injected_anomaly"])
    result = build_entity_windows(logs)
    assert len(result.features) == 2
    assert (result.features["injected_events"] == 0).all()
    assert not result.features["is_anomalous"].any()


def test_scenario_vacio_leido_de_csv_se_normaliza():
    logs = _small_logs((5, 5))
    logs.loc[0, "scenario"] = np.nan
    result = build_entity_windows(logs)
    assert (result.features["injected_kinds"] == "").all()


def test_columnas_requeridas():
    logs = _small_logs((5,))
    with pytest.raises(ValueError, match="faltan columnas"):
        build_entity_windows(logs.drop(columns=["status"]))
    with pytest.raises(TypeError, match="datetime64"):
        build_global_windows(logs.assign(timestamp=logs["timestamp"].astype(str)))
    with pytest.raises(ValueError, match="min_requests"):
        build_entity_windows(logs, min_requests=0)


def test_ventana_global_completa(global_set, dataset):
    features = global_set.features
    assert features["window_start"].is_unique
    assert len(global_set.links) == len(dataset.logs)
    assert (features["n_requests"] >= 1).all()
    assert features["burst_ratio"].iloc[0] == 1.0
    assert np.isfinite(features["burst_ratio"]).all()


def test_features_de_escenario_real(dataset, entity_set):
    scan = entity_set.features[entity_set.features["injected_kinds"].str.contains("path_scan")]
    assert not scan.empty
    assert scan["ratio_sensitive"].max() > 0.5
    assert scan["ratio_4xx"].max() == 1.0

    exfil = entity_set.features[
        entity_set.features["injected_kinds"].str.contains("data_exfiltration")
    ]
    assert exfil["bytes_mean"].max() > 1_000_000
