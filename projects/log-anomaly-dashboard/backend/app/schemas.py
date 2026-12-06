"""Modelos Pydantic de la API."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    levels: list[str]
    alerts_per_day: int
    dataset_start: datetime | None = None
    dataset_end: datetime | None = None


class FeatureContribution(BaseModel):
    feature: str
    contribution: float
    value: float
    reference: float


class GroundTruth(BaseModel):
    is_injected: bool
    kinds: str = ""
    note: str = "ground truth sintético; solo para evaluación"


class AnomalySummary(BaseModel):
    window_id: str
    level: str
    entity: str
    window_start: datetime
    score: float
    daily_rank: int
    is_alert: bool
    static_alert: bool
    threshold: float
    n_requests: float
    ratio_4xx: float
    ratio_5xx: float
    ip_rate_ratio: float | None = None
    path_entropy: float | None = None
    ground_truth: GroundTruth
    top_features: list[FeatureContribution] = Field(default_factory=list)


class AnomalyListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[AnomalySummary]


class RequestRecord(BaseModel):
    request_id: str
    timestamp: datetime
    ip: str
    method: str
    path: str
    status: int
    latency_ms: float
    response_bytes: int
    user_agent: str
    scenario: str


class AnomalyDetail(AnomalySummary):
    window_end: datetime
    features: dict[str, float]
    linked_requests: list[RequestRecord]
    request_count: int


class SeriesPoint(BaseModel):
    window_start: datetime
    n_requests: float
    score: float
    daily_rank: int
    is_alert: bool
    static_alert: bool
    is_injected: bool
    injected_kinds: str = ""


class SeriesResponse(BaseModel):
    count: int
    start: datetime | None
    end: datetime | None
    threshold: float
    alerts_per_day: int
    items: list[SeriesPoint]


class DailyAlertCount(BaseModel):
    day: date
    alerts: int


class LevelMetrics(BaseModel):
    level: str
    n_windows: int
    n_alerts_topk: int
    alerts_per_day_actual: float
    n_static_alerts: int
    n_injected: int
    injected_detected_topk: int
    recall_topk: float | None
    threshold: float
    n_features: int
    scenarios: list[str]
    scenarios_detected_topk: list[str]
    daily_alert_counts: list[DailyAlertCount]
    score_stats: dict[str, float]
    model_params: dict[str, Any]


class DateRange(BaseModel):
    start: datetime | None
    end: datetime | None
    days: int


class MetricsResponse(BaseModel):
    alerts_per_day: int
    n_events: int
    date_range: DateRange
    levels: dict[str, LevelMetrics]
    scenarios: list[str]
    evaluation: dict[str, Any] | None = None
    score_note: str = (
        "score = -score_samples de Isolation Forest; ordenable, no probabilidad"
    )
