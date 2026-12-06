"""CLI: genera el dataset sintético y su manifiesto de evaluación."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from .config import GenerationConfig
from .generator import generate_dataset

DEFAULT_OUT = Path(__file__).resolve().parents[1] / "data" / "access_logs.csv"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m loggen",
        description="Genera logs de acceso web sintéticos con anomalías etiquetadas.",
    )
    parser.add_argument("--seed", type=int, default=42, help="semilla (default: 42)")
    parser.add_argument("--days", type=int, default=7, help="días a generar (default: 7)")
    parser.add_argument(
        "--start",
        default="2026-01-05T00:00:00",
        help="inicio UTC en formato ISO (default: 2026-01-05T00:00:00)",
    )
    parser.add_argument(
        "--base-rate",
        type=float,
        default=22.0,
        help="peticiones/minuto en el pico diario (default: 22)",
    )
    parser.add_argument(
        "--anomaly-scale",
        type=float,
        default=1.0,
        help="multiplicador del volumen de cada escenario (default: 1)",
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="ruta del CSV")
    parser.add_argument(
        "--manifest",
        type=Path,
        default=None,
        help="ruta del JSON (default: <out>.manifest.json)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cfg = GenerationConfig(
        seed=args.seed,
        days=args.days,
        start=datetime.fromisoformat(args.start),
        base_rate=args.base_rate,
        anomaly_scale=args.anomaly_scale,
    )
    result = generate_dataset(cfg)
    logs = result.logs

    out = args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    logs.to_csv(out, index=False, date_format="%Y-%m-%dT%H:%M:%S.%fZ")

    manifest_path = args.manifest or out.with_suffix(".manifest.json")
    manifest = {
        "dataset": "synthetic-web-access-log",
        "version": 1,
        "config": {
            "seed": cfg.seed,
            "days": cfg.days,
            "start": cfg.start.isoformat(),
            "base_rate": cfg.base_rate,
            "anomaly_scale": cfg.anomaly_scale,
        },
        "rows": len(logs),
        "anomaly_rows": int(logs["is_injected_anomaly"].sum()),
        "anomaly_ratio": round(float(logs["is_injected_anomaly"].mean()), 5),
        "columns": list(logs.columns),
        "label_policy": (
            "scenario e is_injected_anomaly son ground truth de evaluación; "
            "el pipeline de ML no debe usarlas como features."
        ),
        "scenarios": [
            {
                **asdict(record),
                "start": record.start.isoformat(),
                "end": record.end.isoformat(),
                "ips": list(record.ips),
            }
            for record in result.scenarios
        ],
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")

    statuses = logs["status"].value_counts().sort_index().to_dict()
    print(f"Generado {out} ({len(logs):,} filas)")
    print(f"  ventana: {cfg.start.isoformat()} → {result.end.isoformat()} ({cfg.days} días)")
    print(
        f"  anomalías inyectadas: {manifest['anomaly_rows']:,} "
        f"({manifest['anomaly_ratio']:.2%})"
    )
    print("  escenarios: " + ", ".join(f"{r.kind}={r.events}" for r in result.scenarios))
    print("  estados: " + ", ".join(f"{code}={count:,}" for code, count in statuses.items()))
    print(f"  manifiesto: {manifest_path}")
    return 0
