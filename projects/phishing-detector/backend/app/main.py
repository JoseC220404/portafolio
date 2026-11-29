"""API FastAPI para detección de phishing."""

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import model as ml_model
from .reputation import trusted_domains
from .schemas import PredictRequest, PredictResponse
from .utils import extract_host, extract_vector


@asynccontextmanager
async def lifespan(app: FastAPI):
    print(f"Modelo cargado con {len(ml_model.feature_cols)} features")
    print(f"Clases: {list(ml_model.model.classes_)}")
    print(f"Dominios de confianza: {len(trusted_domains)}")
    yield


app = FastAPI(
    title="Phishing Detector API",
    version="1.0.0",
    description=(
        "Clasificación de URLs de phishing con regresión logística sobre "
        "features de la URL + capa de reputación Transparente."
    ),
    lifespan=lifespan,
)

# En local se permite cualquier origen para servir el frontend estático;
# en producción se restringe con ALLOWED_ORIGINS="https://dominio,...".
_origins = os.getenv("ALLOWED_ORIGINS", "*")
allow_origins = ["*"] if _origins == "*" else [
    origin.strip() for origin in _origins.split(",") if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/predict", response_model=PredictResponse)
def predict(request: PredictRequest) -> PredictResponse:
    features = extract_vector(request.url)
    result = ml_model.predict_from_features(features)
    model_prediction = result["prediction"]
    model_confidence = result["confidence"]

    prediction = model_prediction
    confidence = model_confidence
    reason = "model"

    if trusted_domains.is_trusted(extract_host(request.url)):
        prediction = "legitima"
        # La reputación es una regla, no una probabilidad: 1.0 es el valor
        # de la decisión, y el frontend lo muestra como "dominio conocido".
        confidence = 1.0
        reason = "trusted_domain"

    return PredictResponse(
        url=request.url,
        prediction=prediction,
        confidence=confidence,
        reason=reason,
        model_prediction=model_prediction,
        model_confidence=model_confidence,
        features=features,
    )
