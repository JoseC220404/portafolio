"""Evaluación del pipeline completo fuera de la distribución del dataset.

PhiUSIIL solo tiene homepages legítimas, así que las métricas del split no
miden URLs reales con path. Este script usa un conjunto pequeño y curado de
casos reales para detectar regresiones de generalización.

Uso: cd backend && python ml/evaluate.py
"""

import sys
from pathlib import Path

# Permite ejecutar `python ml/evaluate.py` desde backend/ o desde cualquier cwd.
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import pandas as pd
from sklearn.metrics import accuracy_score

from app import model as ml_model
from app.reputation import trusted_domains
from app.utils import extract_host, extract_vector
from ml.preprocess import FEATURE_NAMES

STRESS_PATH = Path(__file__).parent / "stress_urls.csv"


def verdict(url: str) -> tuple[str, str]:
    result = ml_model.predict_from_features(extract_vector(url))
    model_prediction = result["prediction"]
    if trusted_domains.is_trusted(extract_host(url)):
        return "legitima", "trusted_domain"
    return model_prediction, "model"


def main() -> None:
    df = pd.read_csv(STRESS_PATH)
    model_preds = [
        ml_model.predict_from_features(extract_vector(url))["prediction"]
        for url in df["url"]
    ]
    pipeline_preds = [verdict(url)[0] for url in df["url"]]
    reasons = [verdict(url)[1] for url in df["url"]]
    y_true = (df["label"] == 1).map({True: "legitima", False: "phishing"})

    print(f"features del modelo: {len(ml_model.feature_cols)} ({len(FEATURE_NAMES)} extraídas)")
    print(f"dominios de confianza: {len(trusted_domains)}")
    print(f"modelo solo:     {accuracy_score(y_true, model_preds):.3f}")
    print(f"pipeline completo: {accuracy_score(y_true, pipeline_preds):.3f}")
    print()
    print(f"{'url':60} {'real':9} {'modelo':9} {'final':9} razon")
    for url, real, mp, fp, reason in zip(
        df["url"], y_true, model_preds, pipeline_preds, reasons
    ):
        flag = "" if real == fp else "  <-- FALLO"
        print(f"{url[:60]:60} {real:9} {mp:9} {fp:9} {reason}{flag}")


if __name__ == "__main__":
    main()
