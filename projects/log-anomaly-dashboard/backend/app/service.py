"""Carga de artefactos y consultas en memoria para el dashboard.

El modelo se carga una vez al arrancar y los scores se calculan para todas las
ventanas en el ``lifespan`` de FastAPI. Ninguna petición reentrena ni puntúa un
modelo: solo filtra y serializa.

Estrategia de alerta: **top-k diario**. Para cada nivel y cada día se ordenan
las ventanas por score y se marcan las ``k`` mejores. El presupuesto es
operativo (alertas revisables por día) y absorbe la deriva de prevalencia que
hacía conservador el umbral estático de train.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from ml import (
    AnomalyModel,
    build_entity_windows,
    build_global_windows,
    feature_contributions,
    load_artifact,
    score_frame,
)
from ml.train import load_logs

from .schemas import (
    AnomalyDetail,
    AnomalySummary,
    DailyAlertCount,
    DateRange,
    FeatureContribution,
    GroundTruth,
    HealthResponse,
    LevelMetrics,
    MetricsResponse,
    RequestRecord,
    SeriesPoint,
    SeriesResponse,
)

BACKEND_DIR = Path(__file__).resolve().parents[1]
DEFAULT_CSV = BACKEND_DIR / "data" / "access_logs.csv"
DEFAULT_ARTIFACTS = BACKEND_DIR / "ml" / "artifacts"
DEFAULT_ALERTS_PER_DAY = 10
LEVELS: tuple[str, ...] = ("entity", "global")


@dataclass(frozen=True)
class LevelData:
    level: str
    model: AnomalyModel
    windows: pd.DataFrame
    links: pd.DataFrame


def _naive(value: datetime | pd.Timestamp) -> pd.Timestamp:
    timestamp = pd.Timestamp(value)
    return timestamp.tz_localize(None) if timestamp.tzinfo else timestamp


class DashboardService:
    """Estado inmutable del dashboard: scores, enlaces y metadatos."""

    def __init__(
        self,
        logs: pd.DataFrame,
        levels: dict[str, LevelData],
        alerts_per_day: int,
        evaluation: dict[str, Any] | None = None,
    ) -> None:
        if alerts_per_day < 1:
            raise ValueError("alerts_per_day debe ser >= 1")
        self.logs = logs
        self.levels = levels
        self.alerts_per_day = alerts_per_day
        self.evaluation = evaluation
        self._index: dict[str, tuple[str, int]] = {}
        self._explain_cache: dict[tuple[str, int], list[FeatureContribution]] = {}
        for level, data in levels.items():
            for position, window_id in enumerate(data.windows["window_id"]):
                self._index[str(window_id)] = (level, position)

    # ------------------------------------------------------------------
    # Construcción de respuestas
    # ------------------------------------------------------------------
    def health(self) -> HealthResponse:
        start, end = self._dataset_span()
        return HealthResponse(
            status="ok",
            levels=list(self.levels),
            alerts_per_day=self.alerts_per_day,
            dataset_start=start,
            dataset_end=end,
        )

    def _dataset_span(self) -> tuple[datetime | None, datetime | None]:
        starts = [data.windows["window_start"] for data in self.levels.values()]
        if not starts:
            return None, None
        start = min(series.min() for series in starts)
        end = max(series.max() for series in starts)
        return start.to_pydatetime(), end.to_pydatetime()

    def _top_features(
        self, level: str, row: pd.Series, top_n: int = 3
    ) -> list[FeatureContribution]:
        key = (str(row["window_id"]), top_n)
        cached = self._explain_cache.get(key)
        if cached is not None:
            return cached
        model = self.levels[level].model
        raw = row.loc[list(model.feature_cols)].to_numpy(dtype=float)
        items = [
            FeatureContribution(**item)
            for item in feature_contributions(model, raw, top_n=top_n)
        ]
        self._explain_cache[key] = items
        return items

    def _summary(
        self, level: str, row: pd.Series, explain: bool = True
    ) -> AnomalySummary:
        model = self.levels[level].model
        return AnomalySummary(
            window_id=str(row["window_id"]),
            level=level,
            entity=str(row["entity"]),
            window_start=pd.Timestamp(row["window_start"]).to_pydatetime(),
            score=float(row["score"]),
            daily_rank=int(row["daily_rank"]),
            is_alert=bool(row["is_alert"]),
            static_alert=bool(row["static_alert"]),
            threshold=float(model.threshold),
            n_requests=float(row["n_requests"]),
            ratio_4xx=float(row["ratio_4xx"]),
            ratio_5xx=float(row["ratio_5xx"]),
            ip_rate_ratio=(
                float(row["ip_rate_ratio"])
                if pd.notna(row.get("ip_rate_ratio"))
                else None
            ),
            path_entropy=(
                float(row["path_entropy"])
                if pd.notna(row.get("path_entropy"))
                else None
            ),
            ground_truth=GroundTruth(
                is_injected=bool(row["is_anomalous"]),
                kinds=str(row.get("injected_kinds", "")),
            ),
            top_features=self._top_features(level, row) if explain else [],
        )

    # ------------------------------------------------------------------
    # Endpoints
    # ------------------------------------------------------------------
    def metrics(self) -> MetricsResponse:
        start, end = self._dataset_span()
        days = 0
        if start is not None and end is not None:
            days = (pd.Timestamp(end).normalize() - pd.Timestamp(start).normalize()).days + 1

        level_metrics: dict[str, LevelMetrics] = {}
        scenarios: set[str] = set()
        for level, data in self.levels.items():
            frame = data.windows
            daily = (
                frame.groupby("date", sort=True)["is_alert"]
                .sum()
                .astype(int)
                .reset_index()
            )
            n_alerts = int(frame["is_alert"].sum())
            n_days = int(frame["date"].nunique())
            injected = int(frame["is_anomalous"].sum())
            detected = int((frame["is_alert"] & frame["is_anomalous"]).sum())
            level_scenarios: set[str] = set()
            detected_scenarios: set[str] = set()
            for row in frame[frame["is_anomalous"]].itertuples():
                for kind in str(row.injected_kinds).split(","):
                    if not kind:
                        continue
                    level_scenarios.add(kind)
                    if bool(row.is_alert):
                        detected_scenarios.add(kind)
            level_metrics[level] = LevelMetrics(
                level=level,
                n_windows=len(frame),
                n_alerts_topk=n_alerts,
                alerts_per_day_actual=(n_alerts / n_days if n_days else 0.0),
                n_static_alerts=int(frame["static_alert"].sum()),
                n_injected=injected,
                injected_detected_topk=detected,
                recall_topk=(detected / injected if injected else None),
                threshold=float(data.model.threshold),
                n_features=len(data.model.feature_cols),
                scenarios=sorted(level_scenarios),
                scenarios_detected_topk=sorted(detected_scenarios),
                daily_alert_counts=[
                    DailyAlertCount(day=row["date"], alerts=int(row["is_alert"]))
                    for _, row in daily.iterrows()
                ],
                score_stats=data.model.score_stats,
                model_params={
                    "n_estimators": int(data.model.model.n_estimators),
                    "max_samples": int(data.model.model.max_samples),
                    "random_state": data.model.random_state,
                    "static_alert_budget": data.model.alert_budget,
                    "contamination": data.model.model.contamination,
                },
            )
            for kinds in frame["injected_kinds"].dropna().astype(str):
                scenarios.update(kind for kind in kinds.split(",") if kind)

        return MetricsResponse(
            alerts_per_day=self.alerts_per_day,
            n_events=len(self.logs),
            date_range=DateRange(start=start, end=end, days=days),
            levels=level_metrics,
            scenarios=sorted(scenarios),
            evaluation=self.evaluation,
        )

    def series(
        self,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> SeriesResponse:
        frame = self.levels["global"].windows
        mask = pd.Series(True, index=frame.index)
        if start is not None:
            mask &= frame["window_start"] >= _naive(start)
        if end is not None:
            mask &= frame["window_start"] <= _naive(end)
        selected = frame.loc[mask].sort_values("window_start", kind="stable")
        items = [
            SeriesPoint(
                window_start=pd.Timestamp(row["window_start"]).to_pydatetime(),
                n_requests=float(row["n_requests"]),
                score=float(row["score"]),
                daily_rank=int(row["daily_rank"]),
                is_alert=bool(row["is_alert"]),
                static_alert=bool(row["static_alert"]),
                is_injected=bool(row["is_anomalous"]),
                injected_kinds=str(row.get("injected_kinds", "")),
            )
            for _, row in selected.iterrows()
        ]
        return SeriesResponse(
            count=len(items),
            start=(
                pd.Timestamp(selected["window_start"].min()).to_pydatetime()
                if len(selected)
                else None
            ),
            end=(
                pd.Timestamp(selected["window_start"].max()).to_pydatetime()
                if len(selected)
                else None
            ),
            threshold=float(self.levels["global"].model.threshold),
            alerts_per_day=self.alerts_per_day,
            items=items,
        )

    def list_anomalies(
        self,
        level: str = "entity",
        start: datetime | None = None,
        end: datetime | None = None,
        scenario: str | None = None,
        min_score: float | None = None,
        alert_only: bool = True,
        static_only: bool = False,
        sort: str = "score",
        limit: int = 50,
        offset: int = 0,
        explain: bool = True,
    ) -> tuple[int, list[AnomalySummary]]:
        selected_levels = list(LEVELS) if level == "both" else [level]
        frames: list[pd.DataFrame] = []
        for name in selected_levels:
            if name not in self.levels:
                raise ValueError(f"nivel inválido: {name}")
            frame = self.levels[name].windows
            mask = pd.Series(True, index=frame.index)
            if start is not None:
                mask &= frame["window_start"] >= _naive(start)
            if end is not None:
                mask &= frame["window_start"] <= _naive(end)
            if scenario:
                mask &= frame["injected_kinds"].astype(str).map(
                    lambda kinds: scenario in kinds.split(",")
                )
            if min_score is not None:
                mask &= frame["score"] >= min_score
            if static_only:
                mask &= frame["static_alert"]
            elif alert_only:
                mask &= frame["is_alert"]
            subset = frame.loc[mask].copy()
            subset["level"] = name
            frames.append(subset)

        combined = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
        total = len(combined)
        if total:
            if sort == "time":
                combined = combined.sort_values(
                    ["window_start", "score"], ascending=[False, False], kind="stable"
                )
            else:
                combined = combined.sort_values(
                    ["score", "window_start"], ascending=[False, False], kind="stable"
                )
            page = combined.iloc[offset : offset + limit]
            items = [
                self._summary(str(row["level"]), row, explain=explain)
                for _, row in page.iterrows()
            ]
        else:
            items = []
        return total, items

    def detail(self, window_id: str) -> AnomalyDetail | None:
        location = self._index.get(window_id)
        if location is None:
            return None
        level, position = location
        data = self.levels[level]
        row = data.windows.iloc[position]
        model = data.model
        links = data.links
        request_ids = links.loc[links["window_id"] == window_id, "request_id"]
        linked = self.logs[self.logs["request_id"].isin(request_ids)].copy()
        linked = linked.sort_values("timestamp", kind="stable")
        requests = [
            RequestRecord(
                request_id=str(item["request_id"]),
                timestamp=pd.Timestamp(item["timestamp"]).to_pydatetime(),
                ip=str(item["ip"]),
                method=str(item["method"]),
                path=str(item["path"]),
                status=int(item["status"]),
                latency_ms=float(item["latency_ms"]),
                response_bytes=int(item["bytes"]),
                user_agent=str(item["user_agent"]),
                scenario=(
                    str(item["scenario"])
                    if pd.notna(item.get("scenario"))
                    else ""
                ),
            )
            for _, item in linked.iterrows()
        ]
        features = {
            column: float(row[column]) for column in model.feature_cols
        }
        summary = self._summary(level, row, explain=False)
        return AnomalyDetail(
            **summary.model_dump(exclude={"top_features"}),
            top_features=self._top_features(level, row, top_n=5),
            window_end=pd.Timestamp(row["window_end"]).to_pydatetime(),
            features=features,
            linked_requests=requests,
            request_count=len(requests),
        )


def _load_evaluation(artifacts_dir: Path) -> dict[str, Any] | None:
    path = artifacts_dir / "phase4_report.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def build_service(
    csv_path: str | Path = DEFAULT_CSV,
    artifacts_dir: str | Path = DEFAULT_ARTIFACTS,
    alerts_per_day: int = DEFAULT_ALERTS_PER_DAY,
) -> DashboardService:
    """Carga logs + artefactos y precalcula scores y alertas top-k diarias."""
    csv_path = Path(csv_path)
    artifacts_dir = Path(artifacts_dir)
    if not csv_path.exists():
        raise FileNotFoundError(
            f"no existe {csv_path}; ejecuta `python -m loggen` y `python -m ml.train`"
        )

    logs = load_logs(csv_path)
    builders = {"entity": build_entity_windows, "global": build_global_windows}
    levels: dict[str, LevelData] = {}
    for level, builder in builders.items():
        artifact = artifacts_dir / f"{level}_iforest.joblib"
        if not artifact.exists():
            raise FileNotFoundError(
                f"no existe {artifact}; ejecuta `python -m ml.train`"
            )
        model = load_artifact(artifact)
        windowed = builder(logs)
        frame = windowed.features.copy()
        frame["score"] = score_frame(model, frame)
        frame["static_alert"] = frame["score"] >= model.threshold
        frame["date"] = frame["window_start"].dt.date
        frame["daily_rank"] = (
            frame.groupby("date")["score"]
            .rank(method="first", ascending=False)
            .astype(int)
        )
        frame["is_alert"] = frame["daily_rank"] <= alerts_per_day
        frame = frame.sort_values(
            ["window_start", "entity"], kind="stable"
        ).reset_index(drop=True)
        levels[level] = LevelData(
            level=level,
            model=model,
            windows=frame,
            links=windowed.links,
        )

    return DashboardService(
        logs=logs,
        levels=levels,
        alerts_per_day=alerts_per_day,
        evaluation=_load_evaluation(artifacts_dir),
    )
