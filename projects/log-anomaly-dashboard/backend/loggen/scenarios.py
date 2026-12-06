"""Escenarios anómalos inyectados sobre el tráfico normal.

Cada escenario tiene una firma distinta y una ventana temporal conocida. El
registro devuelto (``ScenarioRecord``) permite evaluar detección a nivel de
ventana sin que el modelo vea nunca las etiquetas.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import numpy as np
import pandas as pd

from .catalog import NORMAL_PATHS, SENSITIVE_PATHS, USER_AGENTS
from .config import GenerationConfig
from .paths import materialize_paths, path_weights

SCAN_UA = next(ua for ua, _, kind in USER_AGENTS if ua.startswith("sqlmap"))
_JUNK_PREFIXES = ("wp-content", "uploads", "backup", "old", "tmp")


@dataclass(frozen=True)
class ScenarioSpec:
    kind: str
    day: int
    hour: int
    minute: int
    duration_min: int
    rate_per_min: int
    description: str


@dataclass(frozen=True)
class ScenarioRecord:
    kind: str
    start: datetime
    end: datetime
    ips: tuple[str, ...]
    events: int
    description: str


SCENARIO_SPECS: tuple[ScenarioSpec, ...] = (
    ScenarioSpec(
        "traffic_spike", 1, 10, 20, 12, 90,
        "Ráfaga de peticiones desde 4 IPs de datacenter: scraping/DDoS de capa 7.",
    ),
    ScenarioSpec(
        "error_burst_5xx", 2, 15, 5, 8, 45,
        "Fallo de /api/v1/checkout: 500 sostenidos y latencia ×10 en clientes reales.",
    ),
    ScenarioSpec(
        "path_scan", 3, 3, 40, 10, 25,
        "Un IP escanea rutas sensibles y archivos inexistentes (404/403/401).",
    ),
    ScenarioSpec(
        "credential_stuffing", 4, 9, 40, 15, 40,
        "Muchas IPs contra /login con cadencia casi constante y 92 % de 401.",
    ),
    ScenarioSpec(
        "data_exfiltration", 5, 3, 10, 6, 10,
        "Un IP descarga /api/v1/export en horario nocturno con respuestas de MBs.",
    ),
    ScenarioSpec(
        "id_enumeration", 6, 22, 15, 7, 18,
        "Un IP recorre IDs de producto de forma secuencial con cadencia fija.",
    ),
)


def inject_scenarios(
    rng: np.random.Generator, cfg: GenerationConfig, ip_pool: pd.DataFrame
) -> list[tuple[ScenarioRecord, pd.DataFrame]]:
    if cfg.anomaly_scale == 0:
        return []

    result: list[tuple[ScenarioRecord, pd.DataFrame]] = []
    for spec in SCENARIO_SPECS:
        start = pd.Timestamp(cfg.start) + pd.Timedelta(
            days=spec.day, hours=spec.hour, minutes=spec.minute
        )
        end = start + pd.Timedelta(minutes=spec.duration_min)
        if end > pd.Timestamp(cfg.start) + pd.Timedelta(days=cfg.days):
            continue

        n = max(1, round(spec.rate_per_min * spec.duration_min * cfg.anomaly_scale))
        timestamps = _cadence(rng, start, spec.duration_min, n, jitter_s=_jitter(spec.kind))
        frame, ips = _build(rng, spec, n, timestamps, ip_pool)

        record = ScenarioRecord(
            kind=spec.kind,
            start=start.to_pydatetime(),
            end=end.to_pydatetime(),
            ips=tuple(sorted(ips)),
            events=n,
            description=spec.description,
        )
        result.append((record, frame))
    return result


def _build(
    rng: np.random.Generator,
    spec: ScenarioSpec,
    n: int,
    timestamps: pd.DatetimeIndex,
    ip_pool: pd.DataFrame,
) -> tuple[pd.DataFrame, np.ndarray]:
    if spec.kind == "traffic_spike":
        ips = _pick_ips(rng, ip_pool, 4, kind="bot")
        ip_values = rng.choice(ips, size=n)
        idx = rng.choice(len(NORMAL_PATHS), size=n, p=path_weights())
        paths = materialize_paths(rng, [NORMAL_PATHS[i][0] for i in idx])
        methods = np.array([NORMAL_PATHS[i][2] for i in idx], dtype=object)
        status = rng.choice((200, 429, 503), size=n, p=(0.80, 0.15, 0.05)).astype(np.int16)
        latency = np.round(rng.uniform(25, 180, n), 1)
        size_bytes = rng.integers(5_000, 80_000, n)

    elif spec.kind == "error_burst_5xx":
        ips = _pick_ips(rng, ip_pool, 12, exclude_kind="bot")
        ip_values = rng.choice(ips, size=n)
        paths = np.full(n, "/api/v1/checkout", dtype=object)
        methods = np.full(n, "POST", dtype=object)
        status = np.full(n, 500, dtype=np.int16)
        latency = np.round(rng.uniform(2_400, 4_200, n), 1)
        size_bytes = rng.integers(500, 1_500, n)

    elif spec.kind == "path_scan":
        ips = _pick_ips(rng, ip_pool, 1, kind="bot")
        ip_values = np.repeat(ips, n)
        paths = _scan_paths(rng, n)
        methods = np.full(n, "GET", dtype=object)
        status = rng.choice((404, 403, 401), size=n, p=(0.70, 0.20, 0.10)).astype(np.int16)
        latency = np.round(rng.uniform(15, 80, n), 1)
        size_bytes = rng.integers(200, 500, n)

    elif spec.kind == "credential_stuffing":
        ips = _pick_ips(rng, ip_pool, 40)
        ip_values = rng.choice(ips, size=n)
        paths = np.full(n, "/login", dtype=object)
        methods = np.full(n, "POST", dtype=object)
        status = rng.choice((401, 429), size=n, p=(0.92, 0.08)).astype(np.int16)
        latency = np.round(rng.uniform(110, 240, n), 1)
        size_bytes = rng.integers(400, 900, n)

    elif spec.kind == "data_exfiltration":
        ips = _pick_ips(rng, ip_pool, 1, exclude_kind="bot")
        ip_values = np.repeat(ips, n)
        paths = np.array([f"/api/v1/export?page={i}" for i in range(1, n + 1)], dtype=object)
        methods = np.full(n, "GET", dtype=object)
        status = np.full(n, 200, dtype=np.int16)
        latency = np.round(rng.uniform(700, 1_600, n), 1)
        size_bytes = rng.integers(2_000_000, 8_000_000, n)

    elif spec.kind == "id_enumeration":
        ips = _pick_ips(rng, ip_pool, 1, exclude_kind="bot")
        ip_values = np.repeat(ips, n)
        ids = 1000 + np.arange(n)
        paths = np.array([f"/api/v1/products/{pid}" for pid in ids], dtype=object)
        methods = np.full(n, "GET", dtype=object)
        status = np.full(n, 200, dtype=np.int16)
        latency = np.round(rng.uniform(50, 130, n), 1)
        size_bytes = rng.integers(3_000, 6_000, n)

    else:  # pragma: no cover - protege ante specs nuevas sin implementar
        raise ValueError(f"escenario desconocido: {spec.kind}")

    ua_map = dict(zip(ip_pool["ip"], ip_pool["user_agent"]))
    uas = np.array([ua_map[ip] for ip in ip_values], dtype=object)
    if spec.kind == "path_scan":
        uas[:] = SCAN_UA

    frame = pd.DataFrame(
        {
            "timestamp": timestamps,
            "ip": ip_values,
            "method": methods,
            "path": paths,
            "status": status,
            "latency_ms": latency,
            "bytes": size_bytes.astype(np.int64),
            "user_agent": uas,
            "scenario": spec.kind,
            "is_injected_anomaly": True,
        }
    )
    return frame, np.unique(ip_values)


def _pick_ips(
    rng: np.random.Generator,
    ip_pool: pd.DataFrame,
    k: int,
    kind: str | None = None,
    exclude_kind: str | None = None,
) -> np.ndarray:
    candidates = ip_pool
    if kind is not None:
        candidates = candidates[candidates["kind"] == kind]
    if exclude_kind is not None:
        candidates = candidates[candidates["kind"] != exclude_kind]
    k = min(k, len(candidates))
    idx = rng.choice(len(candidates), size=k, replace=False)
    return candidates.iloc[idx]["ip"].to_numpy()


def _cadence(
    rng: np.random.Generator,
    start: pd.Timestamp,
    duration_min: int,
    n: int,
    jitter_s: float,
) -> pd.DatetimeIndex:
    offsets = np.linspace(0.0, duration_min * 60.0, n, endpoint=False)
    offsets = offsets + rng.uniform(-jitter_s, jitter_s, n)
    offsets = np.clip(offsets, 0.0, duration_min * 60.0 - 0.001)
    return start + pd.to_timedelta(offsets, unit="s")


def _jitter(kind: str) -> float:
    # Los bots mantienen una cadencia casi constante; una caída de servicio, no.
    return 0.05 if kind in {"credential_stuffing", "id_enumeration", "path_scan"} else 0.8


def _scan_paths(rng: np.random.Generator, n: int) -> np.ndarray:
    paths: list[str] = []
    for _ in range(n):
        if rng.random() < 0.6:
            paths.append(SENSITIVE_PATHS[int(rng.integers(len(SENSITIVE_PATHS)))])
        else:
            prefix = _JUNK_PREFIXES[int(rng.integers(len(_JUNK_PREFIXES)))]
            paths.append(f"/{prefix}/{int(rng.integers(1000, 99999))}")
    return np.array(paths, dtype=object)
