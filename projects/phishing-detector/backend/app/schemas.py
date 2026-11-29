"""Esquemas Pydantic para la API."""

from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator


class PredictRequest(BaseModel):
    url: str = Field(
        ...,
        min_length=1,
        max_length=2048,
        description="URL a analizar (http o https)",
    )

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        value = value.strip()
        parsed = urlparse(value)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("La URL debe usar http/https y tener un host válido")
        return value


class PredictResponse(BaseModel):
    url: str
    prediction: str
    confidence: float
    reason: str = Field(description='"model" o "trusted_domain"')
    model_prediction: str = Field(description="Veredicto del modelo antes de la reputación")
    model_confidence: float = Field(description="Confianza del modelo antes de la reputación")
    features: dict[str, float | int]
