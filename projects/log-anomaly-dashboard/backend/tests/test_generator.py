from datetime import datetime

import pandas as pd
import pytest

from loggen import LOG_COLUMNS, GenerationConfig, generate_dataset
from loggen.scenarios import SCENARIO_SPECS


def test_esquema_ordenado_y_sin_nulos(dataset):
    logs = dataset.logs
    assert tuple(logs.columns) == LOG_COLUMNS
    assert logs["request_id"].is_unique
    assert logs["timestamp"].is_monotonic_increasing
    assert not logs.isna().any().any()
    assert logs["timestamp"].min() >= pd.Timestamp(dataset.config.start)
    assert logs["timestamp"].max() < pd.Timestamp(dataset.end)
    assert (logs["latency_ms"] > 0).all()
    assert (logs["bytes"] >= 0).all()
    assert logs["status"].between(200, 599).all()


def test_generacion_determinista():
    cfg = GenerationConfig(days=2, base_rate=5.0)
    first = generate_dataset(cfg)
    second = generate_dataset(cfg)
    pd.testing.assert_frame_equal(first.logs, second.logs)
    assert [r.events for r in first.scenarios] == [r.events for r in second.scenarios]

    other = generate_dataset(GenerationConfig(days=2, base_rate=5.0, seed=7))
    assert not first.logs.equals(other.logs)


def test_escenarios_etiquetados_y_minoritarios(dataset):
    logs = dataset.logs
    kinds = {spec.kind for spec in SCENARIO_SPECS}
    assert {r.kind for r in dataset.scenarios} == kinds

    anomalies = logs[logs["is_injected_anomaly"]]
    assert len(anomalies) == sum(r.events for r in dataset.scenarios)
    assert set(anomalies["scenario"]) == kinds
    assert anomalies["is_injected_anomaly"].dtype == bool
    assert 0.0 < anomalies.shape[0] / len(logs) < 0.05

    normal = logs[~logs["is_injected_anomaly"]]
    assert (normal["scenario"] == "").all()


def test_ventanas_de_escenario_coherentes(dataset):
    for record in dataset.scenarios:
        rows = dataset.logs[dataset.logs["scenario"] == record.kind]
        assert len(rows) == record.events
        assert rows["timestamp"].min() >= pd.Timestamp(record.start)
        assert rows["timestamp"].max() <= pd.Timestamp(record.end)
        assert set(rows["ip"]) == set(record.ips)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"days": 0},
        {"base_rate": 0},
        {"anomaly_scale": -1},
    ],
)
def test_configuracion_invalida(kwargs):
    with pytest.raises(ValueError):
        GenerationConfig(**kwargs)


def test_escala_de_anomalias_reduce_eventos():
    base = GenerationConfig(days=7, base_rate=5.0, anomaly_scale=1.0)
    scaled = GenerationConfig(days=7, base_rate=5.0, anomaly_scale=0.25)
    assert sum(r.events for r in generate_dataset(scaled).scenarios) < sum(
        r.events for r in generate_dataset(base).scenarios
    )

    empty = generate_dataset(GenerationConfig(days=7, base_rate=5.0, anomaly_scale=0))
    assert not empty.logs["is_injected_anomaly"].any()
    assert empty.scenarios == ()


def test_trafico_normal_verosimil(dataset):
    normal = dataset.logs[~dataset.logs["is_injected_anomaly"]]
    assert normal["status"].value_counts(normalize=True).idxmax() == 200
    assert set(normal["method"]) <= {"GET", "POST"}
    assert normal["ip"].str.match(
        r"^(192\.0\.2|198\.51\.100|203\.0\.113)\.\d+$"
    ).all()
    assert normal["path"].str.startswith("/").all()
    assert normal["latency_ms"].median() < 200
    assert (normal["timestamp"].dt.hour == 4).sum() < (normal["timestamp"].dt.hour == 11).sum()


def test_fechas_iso_en_configuracion():
    cfg = GenerationConfig(start=datetime(2026, 3, 2, 12, 0), days=1, base_rate=2)
    result = generate_dataset(cfg)
    assert result.logs["timestamp"].min() >= pd.Timestamp("2026-03-02T12:00:00")
