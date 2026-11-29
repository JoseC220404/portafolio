"""Carga del modelo entrenado y utilidades de inferencia."""

from pathlib import Path

import joblib
import numpy as np


ML_DIR = Path(__file__).parent.parent / "ml"

MODEL_PATH = ML_DIR / "model.pkl"
SCALER_PATH = ML_DIR / "scaler.pkl"
FEATURE_COLS_PATH = ML_DIR / "feature_cols.pkl"

CONFIDENCE_EPS = 1e-4

model = joblib.load(MODEL_PATH)
scaler = joblib.load(SCALER_PATH)
feature_cols = joblib.load(FEATURE_COLS_PATH)

PHISHING_IDX = list(model.classes_).index(0)
LEGITIMA_IDX = list(model.classes_).index(1)


def predict_from_features(features: dict) -> dict:
    """Recibe dict {feature_name: value} y devuelve predicción + confianza.

    El vector se construye respetando el orden de feature_cols, que es el
    mismo con el que se entrenó el scaler. Cambiar el orden rompería las
    predicciones silenciosamente.
    """
    vector = np.array([[features[name] for name in feature_cols]])
    vector_scaled = scaler.transform(vector)

    proba = model.predict_proba(vector_scaled)[0]
    pred_class = int(model.classes_[np.argmax(proba)])

    if pred_class == 0:
        label = "phishing"
        confidence = float(proba[PHISHING_IDX])
    else:
        label = "legitima"
        confidence = float(proba[LEGITIMA_IDX])

    confidence = float(min(max(confidence, CONFIDENCE_EPS), 1 - CONFIDENCE_EPS))

    return {
        "prediction": label,
        "confidence": confidence,
    }