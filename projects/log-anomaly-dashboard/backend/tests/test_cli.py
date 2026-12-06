import json

import pandas as pd

from loggen.cli import main


def test_cli_escribe_csv_y_manifiesto(tmp_path):
    out = tmp_path / "logs.csv"
    manifest = tmp_path / "logs.manifest.json"
    code = main(
        [
            "--days", "2",
            "--base-rate", "5",
            "--anomaly-scale", "0.5",
            "--out", str(out),
            "--manifest", str(manifest),
        ]
    )
    assert code == 0

    logs = pd.read_csv(out)
    meta = json.loads(manifest.read_text())

    assert len(logs) == meta["rows"]
    assert int(logs["is_injected_anomaly"].sum()) == meta["anomaly_rows"]
    assert meta["config"]["days"] == 2
    assert meta["scenarios"]
    assert set(meta["columns"]) == set(logs.columns)
    assert logs["timestamp"].str.endswith("Z").all()
    assert meta["anomaly_ratio"] == round(float(logs["is_injected_anomaly"].mean()), 5)
