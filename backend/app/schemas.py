"""Esquemas Pydantic para la API."""

from pydantic import BaseModel, Field

class PredictRequest(BaseModel):
    url: str = Field(..., min_length = 1 , description = "URL a analizar")


class PredictResponse(BaseModel):
    url: str
    prediction: str
    confidence: float
    features: dict
