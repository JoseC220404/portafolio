"""API FastAPI para el Log Anomaly Dashboard.

Sirve scores precalculados por la Fase 4. El modelo se carga una vez en el
``lifespan``; cada petición solo filtra datos en memoria. La alerta principal es
top-k diario (presupuesto operativo), con el umbral estático de train expuesto
como segunda señal.
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware

from .schemas import (
    AnomalyDetail,
    AnomalyListResponse,
    HealthResponse,
    MetricsResponse,
    SeriesResponse,
)
from .service import (
    DEFAULT_ALERTS_PER_DAY,
    DEFAULT_ARTIFACTS,
    DEFAULT_CSV,
    DashboardService,
    build_service,
)


def get_service(request: Request) -> DashboardService:
    return request.app.state.service


ServiceDep = Annotated[DashboardService, Depends(get_service)]


def _cors_origins() -> list[str]:
    raw = os.getenv("ALLOWED_ORIGINS", "*")
    if raw == "*":
        return ["*"]
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


def create_app(
    csv_path: str | Path | None = None,
    artifacts_dir: str | Path | None = None,
    alerts_per_day: int | None = None,
) -> FastAPI:
    csv_source = Path(csv_path or os.getenv("LOGS_CSV", DEFAULT_CSV))
    artifacts = Path(
        artifacts_dir or os.getenv("ARTIFACTS_DIR", DEFAULT_ARTIFACTS)
    )
    budget = int(
        alerts_per_day
        if alerts_per_day is not None
        else os.getenv("ALERTS_PER_DAY", DEFAULT_ALERTS_PER_DAY)
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.service = build_service(csv_source, artifacts, budget)
        yield

    app = FastAPI(
        title="Log Anomaly Dashboard API",
        version="1.0.0",
        description=(
            "Anomalías en logs web con Isolation Forest. Scores precalculados, "
            "alertas top-k diarias y explicación por perturbación de features."
        ),
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins(),
        allow_methods=["GET"],
        allow_headers=["*"],
    )

    @app.get("/health", response_model=HealthResponse)
    def health(service: ServiceDep) -> HealthResponse:
        return service.health()

    @app.get("/metrics", response_model=MetricsResponse)
    def metrics(service: ServiceDep) -> MetricsResponse:
        return service.metrics()

    @app.get("/series", response_model=SeriesResponse)
    def series(
        service: ServiceDep,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> SeriesResponse:
        return service.series(start=start, end=end)

    @app.get("/anomalies", response_model=AnomalyListResponse)
    def anomalies(
        service: ServiceDep,
        level: Literal["entity", "global", "both"] = "entity",
        start: datetime | None = None,
        end: datetime | None = None,
        scenario: str | None = None,
        min_score: float | None = None,
        alert_only: bool = True,
        static_only: bool = False,
        sort: Literal["score", "time"] = "score",
        limit: int = Query(50, ge=1, le=500),
        offset: int = Query(0, ge=0),
        explain: bool = True,
    ) -> AnomalyListResponse:
        total, items = service.list_anomalies(
            level=level,
            start=start,
            end=end,
            scenario=scenario,
            min_score=min_score,
            alert_only=alert_only,
            static_only=static_only,
            sort=sort,
            limit=limit,
            offset=offset,
            explain=explain,
        )
        return AnomalyListResponse(
            total=total, limit=limit, offset=offset, items=items
        )

    @app.get("/anomalies/{window_id}", response_model=AnomalyDetail)
    def anomaly_detail(
        window_id: str,
        service: ServiceDep,
    ) -> AnomalyDetail:
        detail = service.detail(window_id)
        if detail is None:
            raise HTTPException(
                status_code=404,
                detail=f"ventana no encontrada: {window_id}",
            )
        return detail

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)
