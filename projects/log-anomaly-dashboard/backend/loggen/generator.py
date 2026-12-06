"""Generador reproducible de logs de acceso web sintéticos.

El tráfico normal sigue un patrón diurno/semanal con distribuciones de cola
larga (IPs, latencias, bytes). Sobre él se inyectan escenarios anómalos con
firma conocida. Las columnas ``scenario`` e ``is_injected_anomaly`` son
**solo para evaluación**: el pipeline de ML de la Fase 3 no debe usarlas.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from .catalog import NORMAL_PATHS, STATUS_CODES, STATUS_PROBS, USER_AGENTS
from .config import GenerationConfig
from .paths import materialize_paths, path_weights
from .scenarios import ScenarioRecord, inject_scenarios

LOG_COLUMNS: tuple[str, ...] = (
    "request_id",
    "timestamp",
    "ip",
    "method",
    "path",
    "status",
    "latency_ms",
    "bytes",
    "user_agent",
    "scenario",
    "is_injected_anomaly",
)

_IP_BLOCKS: tuple[str, ...] = ("192.0.2", "198.51.100", "203.0.113")
_UA_VALUES = np.array([ua for ua, _, _ in USER_AGENTS], dtype=object)
_UA_WEIGHTS = np.array([w for _, w, _ in USER_AGENTS], dtype=float)
_UA_KINDS = np.array([kind for _, _, kind in USER_AGENTS], dtype=object)


@dataclass(frozen=True)
class GeneratedDataset:
    logs: pd.DataFrame
    scenarios: tuple[ScenarioRecord, ...]
    config: GenerationConfig

    @property
    def end(self) -> datetime:
        return self.config.start + timedelta(days=self.config.days)


def generate_dataset(config: GenerationConfig | None = None) -> GeneratedDataset:
    """Genera el dataset completo, determinista para una misma configuración."""
    cfg = config or GenerationConfig()
    rng = np.random.default_rng(cfg.seed)

    ip_pool = _build_ip_pool(rng)
    normal = _normal_traffic(rng, cfg, ip_pool)
    injected = inject_scenarios(rng, cfg, ip_pool)

    frames = [normal, *(frame for _, frame in injected)]
    logs = pd.concat(frames, ignore_index=True)
    logs = logs.sort_values("timestamp", kind="stable").reset_index(drop=True)
    logs.insert(0, "request_id", "req-" + pd.Series(np.arange(1, len(logs) + 1)).astype(str).str.zfill(7))

    return GeneratedDataset(
        logs=logs.loc[:, LOG_COLUMNS],
        scenarios=tuple(record for record, _ in injected),
        config=cfg,
    )


def _build_ip_pool(rng: np.random.Generator) -> pd.DataFrame:
    """600 IPs de documentación con UA coherente y pesos Zipf (cola larga)."""
    candidates = [f"{block}.{host}" for block in _IP_BLOCKS for host in range(1, 255)]
    chosen = rng.choice(len(candidates), size=600, replace=False)
    ips = [candidates[i] for i in chosen]

    kinds = rng.choice(["desktop", "mobile", "bot"], size=600, p=(0.72, 0.20, 0.08))
    agents = []
    for kind in kinds:
        mask = _UA_KINDS == kind
        agents.append(
            rng.choice(_UA_VALUES[mask], p=_UA_WEIGHTS[mask] / _UA_WEIGHTS[mask].sum())
        )

    weights = 1.0 / np.arange(1, 601) ** 0.85
    rng.shuffle(weights)
    return pd.DataFrame(
        {
            "ip": ips,
            "user_agent": agents,
            "kind": kinds,
            "weight": weights / weights.sum(),
        }
    )


def _normal_traffic(
    rng: np.random.Generator, cfg: GenerationConfig, ip_pool: pd.DataFrame
) -> pd.DataFrame:
    minutes = cfg.days * 1440
    minute_idx = np.arange(minutes)
    minute_times = pd.Timestamp(cfg.start) + pd.to_timedelta(minute_idx, unit="m")
    hours = minute_times.hour.to_numpy()
    weekdays = minute_times.dayofweek.to_numpy()

    # Dos picos (mañana y tarde), valle nocturno y caída de fin de semana.
    daily = 0.16 + 0.84 * (
        np.exp(-((hours - 10.5) / 2.6) ** 2)
        + 0.85 * np.exp(-((hours - 19.0) / 2.2) ** 2)
    )
    weekly = np.where(weekdays >= 5, 0.70, np.where(weekdays == 4, 0.95, 1.0))
    counts = rng.poisson(cfg.base_rate * daily * weekly)

    n = int(counts.sum())
    minute_of_event = np.repeat(minute_idx, counts)
    timestamps = pd.Timestamp(cfg.start) + pd.to_timedelta(minute_of_event, unit="m") + pd.to_timedelta(
        rng.random(n) * 60.0, unit="s"
    )

    ip_idx = rng.choice(len(ip_pool), size=n, p=ip_pool["weight"].to_numpy())
    path_idx = rng.choice(len(NORMAL_PATHS), size=n, p=path_weights())
    paths = materialize_paths(rng, [NORMAL_PATHS[i][0] for i in path_idx])
    methods = np.array([NORMAL_PATHS[i][2] for i in path_idx], dtype=object)
    status = _sample_status(rng, paths)
    latency = _sample_latency(rng, paths, status)
    size_bytes = _sample_bytes(rng, paths, status)

    return pd.DataFrame(
        {
            "timestamp": timestamps,
            "ip": ip_pool["ip"].to_numpy()[ip_idx],
            "method": methods,
            "path": paths,
            "status": status,
            "latency_ms": latency,
            "bytes": size_bytes,
            "user_agent": ip_pool["user_agent"].to_numpy()[ip_idx],
            "scenario": "",
            "is_injected_anomaly": False,
        }
    )


def _sample_status(rng: np.random.Generator, paths: np.ndarray) -> np.ndarray:
    status = rng.choice(STATUS_CODES, size=len(paths), p=STATUS_PROBS).astype(np.int16)

    admin = paths == "/admin"
    if admin.any():
        status[admin] = rng.choice((401, 403), size=int(admin.sum()), p=(0.6, 0.4))

    login = paths == "/login"
    if login.any():
        failed = login & (rng.random(len(paths)) < 0.08)
        status[failed] = 401

    api = np.char.startswith(paths.astype(str), "/api/")
    if api.any():
        status[api & (rng.random(len(paths)) < 0.005)] = 500

    return status


def _sample_latency(
    rng: np.random.Generator, paths: np.ndarray, status: np.ndarray
) -> np.ndarray:
    medians = _path_medians(paths, static=35.0, api=110.0, export=500.0, login=160.0, admin=90.0, product=70.0)
    latency = rng.lognormal(np.log(medians), 0.55)
    latency = np.where(status >= 500, latency * 4.0, latency)
    latency = np.where(status == 429, latency * 2.5, latency)
    latency = np.where(status == 304, latency * 0.5, latency)
    latency = np.where(status == 404, latency * 0.8, latency)
    return np.round(latency, 1)


def _sample_bytes(
    rng: np.random.Generator, paths: np.ndarray, status: np.ndarray
) -> np.ndarray:
    medians = _path_medians(
        paths, static=16_000.0, api=1_400.0, export=350_000.0, login=600.0, admin=900.0, product=4_500.0
    )
    size = rng.lognormal(np.log(medians), 0.8)
    size = np.where(status == 304, 0.0, size)
    size = np.where(np.isin(status, (401, 403, 404)), rng.lognormal(np.log(350.0), 0.5, size=len(size)), size)
    size = np.where(status >= 500, rng.lognormal(np.log(800.0), 0.5, size=len(size)), size)
    return size.astype(np.int64)


def _path_medians(paths: np.ndarray, **medians: float) -> np.ndarray:
    """Asigna una mediana base según la familia de ruta."""
    as_str = paths.astype(str)
    conditions = [
        np.char.startswith(as_str, "/api/v1/export"),
        np.char.startswith(as_str, "/api/"),
        as_str == "/login",
        as_str == "/admin",
        np.char.startswith(as_str, "/product/"),
    ]
    return np.select(
        conditions,
        [
            medians["export"],
            medians["api"],
            medians["login"],
            medians["admin"],
            medians["product"],
        ],
        default=medians["static"],
    )
