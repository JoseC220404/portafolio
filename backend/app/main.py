"""API FastAPI para detección de phishing."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from .import model as ml_model
from .schemas import PredictRequest, PredictResponse
from .utils import extract_vector

@asynccontextmanager
async def lifespan(app: FastAPI):
    print(f"Modelo cargado con {len(ml_model.feature_cols)} features")
    print(f"Clases: {list(ml_model.model.classes_)}")
    yield

app = FastAPI(
    title = "Phishing Detector API",
    version = "0.1.0",
    lifespan = lifespan, 
)

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/predict", response_model = PredictResponse)
def predict(request: PredictRequest):
    features = extract_vector(request.url)
    result = ml_model.predict_from_features(features)
    return PredictResponse(
        url = request.url,
        prediction = result["prediction"],
        confidence = result["confidence"],
        features = features,
    )

