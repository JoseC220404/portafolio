"""Fase 4: entrena Isolation Forest por nivel, evalúa y persiste artefactos.

Uso::

    cd backend
    .venv/bin/python -m loggen                    # dataset (si no existe)
    .venv/bin/python -m ml.train                  # entrena entity + global

El CSV es la fuente de datos; el manifiesto del generador aporta los inicios de
escenario para medir latencia. Las etiquetas solo se leen para evaluar. El
presupuesto de alertas (``--budget``) fija el umbral como cuantil de train.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .baseline import DEFAULT_SIGNALS, DEFAULT_SPAN, baseline_scores
from .dataset import PreparedDataset, prepare_dataset
from .evaluate import (
    SPLITS,
    detection_latency,
    evaluate_prepared,
    split_masks,
    stability_across_budgets,
    stability_across_seeds,
    threshold_sweep,
)
from .explain import explain_top_anomalies
from .model import (
    DEFAULT_ALERT_BUDGET,
    DEFAULT_MAX_SAMPLES,
    DEFAULT_N_ESTIMATORS,
    DEFAULT_RANDOM_STATE,
    AnomalyModel,
    artifact_metadata,
    save_artifact,
    scores_for_prepared,
    threshold_for_budget,
    train_anomaly_model,
)
from .preprocess import (
    ENTITY_FEATURES,
    GLOBAL_FEATURES,
    build_entity_windows,
    build_global_windows,
)

BACKEND_DIR = Path(__file__).resolve().parents[1]
DEFAULT_CSV = BACKEND_DIR / "data" / "access_logs.csv"
DEFAULT_ARTIFACTS = BACKEND_DIR / "ml" / "artifacts"
LEVELS: dict[str, tuple[Any, tuple[str, ...]]] = {
    "entity": (build_entity_windows, ENTITY_FEATURES),
    "global": (build_global_windows, GLOBAL_FEATURES),
}


def load_logs(path: str | Path) -> pd.DataFrame:
    """Carga el CSV generado y normaliza el timestamp a UTC naive."""
    source = Path(path)
    if not source.exists():
        raise FileNotFoundError(
            f"no existe {source}; genera el dataset con `python -m loggen`"
        )
    logs = pd.read_csv(source)
    logs["timestamp"] = pd.to_datetime(logs["timestamp"], utc=True).dt.tz_convert(None)
    if "is_injected_anomaly" in logs.columns:
        logs["is_injected_anomaly"] = logs["is_injected_anomaly"].astype(bool)
    return logs


def load_scenarios(path: str | Path | None) -> list[dict[str, Any]] | None:
    if path is None:
        return None
    manifest = Path(path)
    if not manifest.exists():
        return None
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    return payload.get("scenarios")


def _full_scores(
    anomaly_model: AnomalyModel, prepared: PreparedDataset
) -> np.ndarray:
    """Recompone los scores de los tres splits en el orden de ``labeled``."""
    by_split = scores_for_prepared(anomaly_model, prepared)
    masks = split_masks(prepared)
    result = np.empty(len(prepared.labeled), dtype=np.float64)
    for split in SPLITS:
        result[masks[split]] = by_split[split]
    return result


def train_level(
    logs: pd.DataFrame,
    level: str,
    budget: float = DEFAULT_ALERT_BUDGET,
    random_state: int = DEFAULT_RANDOM_STATE,
    n_estimators: int = DEFAULT_N_ESTIMATORS,
    max_samples: int = DEFAULT_MAX_SAMPLES,
    scenarios: Sequence[dict[str, Any]] | None = None,
    stability_k: int = 50,
    stability_seeds: int = 5,
    top_n: int = 20,
) -> tuple[AnomalyModel, PreparedDataset, dict[str, Any]]:
    """Entrena y evalúa un nivel; no escribe archivos (lo hace el CLI)."""
    if level not in LEVELS:
        raise ValueError(f"nivel inválido: {level}; usa {sorted(LEVELS)}")
    builder, feature_cols = LEVELS[level]
    windows = builder(logs)
    prepared = prepare_dataset(windows.features, feature_cols=feature_cols)

    anomaly_model = train_anomaly_model(
        prepared,
        level=level,
        budget=budget,
        random_state=random_state,
        n_estimators=n_estimators,
        max_samples=max_samples,
    )
    baseline = baseline_scores(prepared.labeled)
    evaluation = evaluate_prepared(
        anomaly_model, prepared, baseline=baseline
    )

    masks = split_masks(prepared)
    test_ids = prepared.labeled.loc[masks["test"], "window_id"].to_numpy()
    train_scores = scores_for_prepared(anomaly_model, prepared)["train"]
    test_scores = scores_for_prepared(anomaly_model, prepared)["test"]

    stability = {
        "across_seeds": stability_across_seeds(
            prepared,
            split="test",
            k=stability_k,
            seeds=tuple(range(stability_seeds)),
            budget=budget,
        ),
        "across_budgets": stability_across_budgets(
            train_scores, test_scores, test_ids
        ),
        "note": (
            "contamination no se usa para alertar: solo desplaza offset_ de "
            "sklearn y no reordena score_samples; el ranking es invariante."
        ),
    }

    all_scores = _full_scores(anomaly_model, prepared)
    latency = detection_latency(
        prepared.labeled,
        all_scores,
        anomaly_model.threshold,
        scenarios=scenarios,
    )
    latency_by_budget = {
        f"{budget_value:g}": detection_latency(
            prepared.labeled,
            all_scores,
            threshold_for_budget(train_scores, budget_value),
            scenarios=scenarios,
        )
        for budget_value in (0.02, 0.03, 0.05)
    }
    test_timestamps = prepared.labeled.loc[masks["test"], "window_start"]
    sweep = {
        "iforest": threshold_sweep(
            train_scores,
            test_scores,
            prepared.y_test,
            timestamps=test_timestamps,
        ),
        "baseline_ewma": threshold_sweep(
            baseline[masks["train"]],
            baseline[masks["test"]],
            prepared.y_test,
            timestamps=test_timestamps,
        ),
    }

    report = {
        "level": level,
        "params": {
            "n_estimators": n_estimators,
            "max_samples": max_samples,
            "contamination": "auto",
            "random_state": random_state,
            "alert_budget": budget,
        },
        "sizes": prepared.sizes,
        "n_features": len(prepared.feature_cols),
        "feature_cols": list(prepared.feature_cols),
        "iforest_threshold": anomaly_model.threshold,
        "baseline_ewma": {
            "signals": list(DEFAULT_SIGNALS),
            "span": DEFAULT_SPAN,
            "threshold": evaluation["baseline_threshold"],
        },
        "evaluation": evaluation,
        "stability": stability,
        "detection_latency": latency,
        "detection_latency_by_budget": latency_by_budget,
        "threshold_sweep_test": sweep,
        "top_anomalies_test": explain_top_anomalies(
            anomaly_model,
            prepared,
            split="test",
            top_n=top_n,
            features_per_window=3,
        ),
        "caveats": [
            (
                "val/test tienen 6-7 ventanas anómalas (entidad): las métricas de "
                "generalización son indicativas, no concluyentes."
            ),
            "El ground truth es sintético; no demuestra rendimiento en logs reales.",
            "El umbral se calibró sobre train; deriva de concepto exige reentrenar.",
            (
                "El periodo de train concentra escenarios extremos (6.9 % de ventanas "
                "anómalas frente a 1.4 % en test); el umbral estático resulta "
                "conservador. El barrido de presupuesto cuantifica esa transferencia."
            ),
            "ROC-AUC es diagnóstico; la métrica de despliegue es el ranking top-k.",
        ],
    }
    return anomaly_model, prepared, report


def _json_default(value: Any) -> Any:
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, (pd.Timestamp,)):
        return value.isoformat()
    raise TypeError(f"no serializable: {type(value)!r}")


def save_level_artifacts(
    anomaly_model: AnomalyModel,
    prepared: PreparedDataset,
    report: dict[str, Any],
    artifacts_dir: str | Path = DEFAULT_ARTIFACTS,
) -> dict[str, Path]:
    target = Path(artifacts_dir)
    target.mkdir(parents=True, exist_ok=True)
    level = anomaly_model.level

    model_path = save_artifact(anomaly_model, target / f"{level}_iforest.joblib")
    metadata_path = target / f"{level}_metadata.json"
    metadata_path.write_text(
        json.dumps(
            artifact_metadata(anomaly_model, prepared.sizes),
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    report_path = target / f"{level}_evaluation.json"
    report_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False, default=_json_default)
        + "\n",
        encoding="utf-8",
    )
    return {
        "model": model_path,
        "metadata": metadata_path,
        "report": report_path,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m ml.train",
        description="Entrena Isolation Forest, evalúa con ground truth y guarda artefactos.",
    )
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV, help="CSV de logs")
    parser.add_argument(
        "--manifest",
        type=Path,
        default=None,
        help="manifiesto con escenarios (default: <csv>.manifest.json)",
    )
    parser.add_argument(
        "--level",
        choices=("entity", "global", "both"),
        default="both",
        help="nivel a entrenar (default: both)",
    )
    parser.add_argument(
        "--budget",
        type=float,
        default=DEFAULT_ALERT_BUDGET,
        help="fracción de ventanas de train que serán alerta (default: 0.005)",
    )
    parser.add_argument("--seed", type=int, default=DEFAULT_RANDOM_STATE)
    parser.add_argument("--n-estimators", type=int, default=DEFAULT_N_ESTIMATORS)
    parser.add_argument("--max-samples", type=int, default=DEFAULT_MAX_SAMPLES)
    parser.add_argument(
        "--artifacts", type=Path, default=DEFAULT_ARTIFACTS, help="directorio de salida"
    )
    parser.add_argument("--stability-k", type=int, default=50)
    parser.add_argument("--stability-seeds", type=int, default=5)
    parser.add_argument("--top-n", type=int, default=20)
    return parser


def _print_level(report: dict[str, Any]) -> None:
    level = report["level"]
    test = report["evaluation"]["splits"]["test"]
    print(f"\n[{level}] {report['sizes']} · umbral IF={report['iforest_threshold']:.4f}")
    for name in ("iforest", "baseline_ewma"):
        metrics = test[name]
        print(
            f"  {name:13s} recall={metrics['recall']} "
            f"precision={metrics['precision']:.3f} "
            f"FPR/1000={metrics['fpr_per_1000']} "
            f"alertas/día={metrics['alerts_per_day']:.2f} "
            f"ROC-AUC={metrics['roc_auc']}"
        )
    stability = report["stability"]["across_seeds"]
    print(
        f"  estabilidad top-{stability['k']} entre semillas: "
        f"Jaccard medio={stability['mean_jaccard']:.3f}"
    )
    print("  barrido de umbral en test (budget de train → recall/alertas):")
    for name in ("iforest", "baseline_ewma"):
        parts = []
        for row in report["threshold_sweep_test"][name]:
            recall = "n/a" if row["recall"] is None else f"{row['recall']:.2f}"
            parts.append(f"{row['budget']:g}:{recall}/{row['n_alerts']}")
        print(f"    {name:13s} " + "  ".join(parts))
    for item in report["detection_latency"]:
        latency = item["latency_windows"]
        print(
            f"  {item['kind']:20s} alerta={item['alerted']} "
            f"latencia={latency if latency is None else f'{latency:.0f} min'}"
        )
    print("  top-5 test:")
    for item in report["top_anomalies_test"][:5]:
        features = ", ".join(
            f"{f['feature']}({f['contribution']:+.3f})"
            for f in item["top_features"]
        )
        print(
            f"    {item['window_id']} score={item['score']:.4f} "
            f"gt={item['is_anomalous']} [{features}]"
        )


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logs = load_logs(args.csv)
    manifest = args.manifest or args.csv.with_suffix(".manifest.json")
    scenarios = load_scenarios(manifest)
    levels = list(LEVELS) if args.level == "both" else [args.level]

    print(
        f"logs={len(logs):,} · niveles={levels} · budget={args.budget} · "
        f"escenarios={'manifiesto' if scenarios else 'derivados'}"
    )
    summary: dict[str, Any] = {"budget": args.budget, "levels": {}}
    for level in levels:
        anomaly_model, prepared, report = train_level(
            logs,
            level,
            budget=args.budget,
            random_state=args.seed,
            n_estimators=args.n_estimators,
            max_samples=args.max_samples,
            scenarios=scenarios,
            stability_k=args.stability_k,
            stability_seeds=args.stability_seeds,
            top_n=args.top_n,
        )
        paths = save_level_artifacts(
            anomaly_model, prepared, report, artifacts_dir=args.artifacts
        )
        summary["levels"][level] = {
            "sizes": report["sizes"],
            "iforest_threshold": report["iforest_threshold"],
            "baseline_threshold": report["baseline_ewma"]["threshold"],
            "test": report["evaluation"]["splits"]["test"],
            "stability_top_k": report["stability"]["across_seeds"],
            "detection_latency": report["detection_latency"],
            "paths": {name: path.name for name, path in paths.items()},
        }
        _print_level(report)

    summary_path = Path(args.artifacts) / "phase4_report.json"
    summary_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False, default=_json_default) + "\n",
        encoding="utf-8",
    )
    print(f"\nArtefactos y evaluación en {Path(args.artifacts)}")
    print(f"Resumen: {summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
