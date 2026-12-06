import numpy as np
import pandas as pd
import pytest


def _scenario(dataset, kind: str) -> pd.DataFrame:
    return dataset.logs[dataset.logs["scenario"] == kind]


def test_spike_sostenido(dataset):
    rows = _scenario(dataset, "traffic_spike")
    duration_min = (rows["timestamp"].max() - rows["timestamp"].min()).total_seconds() / 60
    assert len(rows) / duration_min > 60
    assert set(rows["status"]) <= {200, 429, 503}
    assert (rows["status"] == 429).mean() > 0.05


def test_rafaga_5xx(dataset):
    rows = _scenario(dataset, "error_burst_5xx")
    assert (rows["status"] == 500).all()
    assert set(rows["path"]) == {"/api/v1/checkout"}
    assert rows["latency_ms"].median() > 2_000


def test_escaneo_de_rutas(dataset):
    rows = _scenario(dataset, "path_scan")
    assert set(rows["status"]) <= {401, 403, 404}
    assert rows["path"].nunique() > 20
    sensitive = rows["path"].str.contains(r"\.env|\.git|wp-|phpmyadmin|etc/passwd|actuator")
    assert sensitive.mean() > 0.3
    assert rows["user_agent"].str.startswith("sqlmap").all()


def test_credential_stuffing(dataset):
    rows = _scenario(dataset, "credential_stuffing")
    assert set(rows["path"]) == {"/login"}
    assert set(rows["method"]) == {"POST"}
    assert (rows["status"] == 401).mean() > 0.85
    gaps = rows["timestamp"].sort_values().diff().dt.total_seconds().dropna()
    assert gaps.std() < 0.5


def test_exfiltracion_nocturna(dataset):
    rows = _scenario(dataset, "data_exfiltration")
    assert set(rows["status"]) == {200}
    assert rows["bytes"].median() > 2_000_000
    assert set(rows["timestamp"].dt.hour) == {3}
    assert rows["path"].str.startswith("/api/v1/export?page=").all()


def test_enumeracion_secuencial(dataset):
    rows = _scenario(dataset, "id_enumeration").sort_values("timestamp")
    ids = rows["path"].str.rsplit("/", n=1).str[-1].astype(int).to_numpy()
    assert np.all(np.diff(ids) == 1)
    assert set(rows["status"]) == {200}


@pytest.mark.parametrize(
    ("kind", "min_distinct_ips"),
    [
        ("traffic_spike", 4),
        ("error_burst_5xx", 12),
        ("credential_stuffing", 40),
    ],
)
def test_multiples_ips_por_escenario(dataset, kind, min_distinct_ips):
    assert _scenario(dataset, kind)["ip"].nunique() >= min_distinct_ips
