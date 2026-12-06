"""Ventanas de 60 s y features numéricas a partir de logs crudos.

Dos niveles complementarios:

* ``build_global_windows``: una fila por minuto observado; detecta picos,
  ráfagas de error y caídas que afectan al servicio completo.
* ``build_entity_windows``: una fila por ``(minuto, ip)`` con al menos
  ``MIN_ENTITY_REQUESTS`` peticiones; detecta escaneos, enumeración, fuerza
  bruta y exfiltración por entidad.

Las etiquetas de evaluación (``EVAL_COLUMNS``) nunca forman parte de
``ENTITY_FEATURES`` / ``GLOBAL_FEATURES``. Cada fila enlaza con sus
``request_id`` originales mediante ``WindowedSet.links``.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

WINDOW_FREQ = "60s"
MIN_ENTITY_REQUESTS = 2

METADATA_COLUMNS: tuple[str, ...] = (
    "window_id",
    "level",
    "entity",
    "window_start",
    "window_end",
    "first_seen",
    "last_seen",
)
EVAL_COLUMNS: tuple[str, ...] = ("injected_events", "is_anomalous", "injected_kinds")

ENTITY_FEATURES: tuple[str, ...] = (
    "n_requests",
    "requests_per_sec",
    "distinct_paths",
    "path_diversity",
    "distinct_user_agents",
    "ratio_4xx",
    "ratio_5xx",
    "ratio_401_403",
    "ratio_404",
    "ratio_post",
    "ratio_sensitive",
    "ratio_traversal",
    "ratio_admin",
    "latency_mean",
    "latency_p95",
    "latency_std",
    "bytes_mean",
    "path_entropy",
    "ua_entropy",
    "inter_arrival_mean",
    "inter_arrival_std",
    "hour_sin",
    "hour_cos",
    "weekday",
    "is_weekend",
    "ip_prior_windows",
    "ip_prior_requests",
    "ip_rate_ratio",
)

GLOBAL_FEATURES: tuple[str, ...] = (
    "n_requests",
    "requests_per_sec",
    "distinct_ips",
    "distinct_paths",
    "path_diversity",
    "ratio_4xx",
    "ratio_5xx",
    "ratio_401_403",
    "ratio_404",
    "ratio_post",
    "ratio_sensitive",
    "latency_mean",
    "latency_p95",
    "latency_std",
    "bytes_mean",
    "path_entropy",
    "ua_entropy",
    "inter_arrival_mean",
    "inter_arrival_std",
    "hour_sin",
    "hour_cos",
    "weekday",
    "is_weekend",
    "burst_ratio",
)

REQUIRED_LOG_COLUMNS: tuple[str, ...] = (
    "request_id",
    "timestamp",
    "ip",
    "method",
    "path",
    "status",
    "latency_ms",
    "bytes",
    "user_agent",
)

# Rutas típicas de ataque; se agrupan para no crear features por ruta concreta
# (evita memorizar rutas y mantiene el modelo estable ante nuevas variantes).
SENSITIVE_PATTERN = (
    r"(?:^/\.env|^/\.git|wp-login|wp-admin|phpmyadmin|server-status|actuator|"
    r"/console|phpunit|etc/passwd|^/admin)"
)


@dataclass(frozen=True)
class WindowedSet:
    features: pd.DataFrame
    links: pd.DataFrame  # window_id, request_id
    level: str
    feature_cols: tuple[str, ...]


def build_entity_windows(
    logs: pd.DataFrame,
    freq: str = WINDOW_FREQ,
    min_requests: int = MIN_ENTITY_REQUESTS,
) -> WindowedSet:
    """Agrega por ``(ventana, ip)`` y conserva solo ventanas con tráfico útil."""
    if min_requests < 1:
        raise ValueError("min_requests debe ser >= 1")
    return _build(logs, level="entity", freq=freq, min_requests=min_requests)


def build_global_windows(logs: pd.DataFrame, freq: str = WINDOW_FREQ) -> WindowedSet:
    """Agrega el servicio completo por ventana (todas las ventanas observadas)."""
    return _build(logs, level="global", freq=freq, min_requests=1)


def _build(
    logs: pd.DataFrame, level: str, freq: str, min_requests: int
) -> WindowedSet:
    base = _prepare_base(logs, freq)
    keys = ["window_start"] if level == "global" else ["window_start", "ip"]
    grouped = base.groupby(keys, sort=True)

    agg = grouped.agg(
        n_requests=("request_id", "size"),
        n_4xx=("is_4xx", "sum"),
        n_5xx=("is_5xx", "sum"),
        n_401_403=("is_401_403", "sum"),
        n_404=("is_404", "sum"),
        n_post=("is_post", "sum"),
        n_sensitive=("is_sensitive", "sum"),
        n_traversal=("is_traversal", "sum"),
        n_admin=("is_admin", "sum"),
        distinct_ips=("ip", "nunique"),
        distinct_paths=("path", "nunique"),
        distinct_user_agents=("user_agent", "nunique"),
        latency_mean=("latency_ms", "mean"),
        latency_std=("latency_ms", "std"),
        bytes_mean=("bytes", "mean"),
        first_seen=("timestamp", "min"),
        last_seen=("timestamp", "max"),
        injected_events=("is_injected_anomaly", "sum"),
    )
    # ``quantile`` vectorizado: un lambda por grupo cuesta ~30 s con 25 k grupos.
    agg["latency_p95"] = grouped["latency_ms"].quantile(0.95)
    extras = _group_extras(base, keys, agg.index)
    frame = agg.join(extras).reset_index()

    if level == "entity":
        frame = frame.rename(columns={"ip": "entity"})
    else:
        frame["entity"] = "global"

    frame = _add_ratios(frame, freq)
    frame = _add_time_features(frame)

    if level == "entity":
        frame = _add_entity_history(frame)
        frame = frame[frame["n_requests"] >= min_requests]
        feature_cols = ENTITY_FEATURES
        sort_keys = ["window_start", "entity"]
    else:
        frame = _add_global_baseline(frame)
        feature_cols = GLOBAL_FEATURES
        sort_keys = ["window_start"]

    frame["window_end"] = frame["window_start"] + pd.Timedelta(freq)
    frame["window_id"] = (
        frame["window_start"].dt.strftime("%Y%m%dT%H%M%S")
        + "|"
        + frame["entity"].astype(str)
    )
    frame["level"] = level
    frame["is_anomalous"] = frame["injected_events"] > 0
    frame = frame.sort_values(sort_keys, kind="stable").reset_index(drop=True)
    frame = numeric_fill(frame, feature_cols)

    links = _build_links(base, frame, level)
    columns = list(METADATA_COLUMNS) + list(feature_cols) + list(EVAL_COLUMNS)
    return WindowedSet(
        features=frame.loc[:, columns],
        links=links,
        level=level,
        feature_cols=feature_cols,
    )


def _prepare_base(logs: pd.DataFrame, freq: str) -> pd.DataFrame:
    missing = set(REQUIRED_LOG_COLUMNS) - set(logs.columns)
    if missing:
        raise ValueError(f"faltan columnas en los logs: {sorted(missing)}")
    if not pd.api.types.is_datetime64_any_dtype(logs["timestamp"]):
        raise TypeError("timestamp debe ser datetime64")

    base = logs.loc[:, list(REQUIRED_LOG_COLUMNS)].copy()
    # En producción no habrá ground truth: el pipeline debe funcionar sin él.
    # Un CSV vacío convierte `scenario` en NaN; se normaliza para agrupar igual.
    scenario = (
        logs["scenario"] if "scenario" in logs.columns else pd.Series("", index=logs.index)
    )
    injected = (
        logs["is_injected_anomaly"]
        if "is_injected_anomaly" in logs.columns
        else pd.Series(False, index=logs.index)
    )
    base["scenario"] = scenario.fillna("").astype(str)
    base["is_injected_anomaly"] = injected.fillna(False).astype(bool)

    base["window_start"] = base["timestamp"].dt.floor(freq)
    status = base["status"]
    path = base["path"].astype(str)
    base["is_4xx"] = status.between(400, 499)
    base["is_5xx"] = status.between(500, 599)
    base["is_401_403"] = status.isin((401, 403))
    base["is_404"] = status == 404
    base["is_post"] = base["method"] == "POST"
    base["is_sensitive"] = path.str.contains(SENSITIVE_PATTERN, regex=True)
    base["is_traversal"] = path.str.contains(r"\.\./", regex=True)
    base["is_admin"] = path.str.startswith("/admin")
    return base


def _group_extras(
    base: pd.DataFrame, keys: list[str], index: pd.Index
) -> pd.DataFrame:
    """Entropías y cadencia calculadas de forma vectorizada (sin apply por grupo)."""
    levels = list(range(len(keys)))
    extras = pd.DataFrame(index=index)

    for column, target in (("path", "path_entropy"), ("user_agent", "ua_entropy")):
        counts = base.groupby(keys + [column], sort=False).size()
        totals = counts.groupby(level=levels).transform("sum")
        probabilities = counts / totals
        entropy = (-probabilities * np.log2(probabilities)).groupby(level=levels).sum()
        extras[target] = entropy.reindex(index)

    ordered = base.sort_values(keys + ["timestamp"], kind="stable")
    gaps = ordered.groupby(keys, sort=False)["timestamp"].diff().dt.total_seconds()
    ordered = ordered.assign(_gap=gaps)
    grouped_gaps = ordered.groupby(keys, sort=False)["_gap"]
    extras["inter_arrival_mean"] = grouped_gaps.mean().reindex(index)
    extras["inter_arrival_std"] = grouped_gaps.std(ddof=0).reindex(index)

    anomalies = base[base["is_injected_anomaly"] & (base["scenario"] != "")]
    kinds = anomalies.groupby(keys, sort=False)["scenario"].agg(
        lambda values: ",".join(sorted(set(values)))
    )
    extras["injected_kinds"] = kinds.reindex(index).fillna("")

    return extras.fillna(0.0)


def _add_ratios(frame: pd.DataFrame, freq: str) -> pd.DataFrame:
    n = frame["n_requests"].astype(float)
    ratios = {
        "ratio_4xx": "n_4xx",
        "ratio_5xx": "n_5xx",
        "ratio_401_403": "n_401_403",
        "ratio_404": "n_404",
        "ratio_post": "n_post",
        "ratio_sensitive": "n_sensitive",
        "ratio_traversal": "n_traversal",
        "ratio_admin": "n_admin",
    }
    for target, source in ratios.items():
        frame[target] = frame[source] / n
    frame["requests_per_sec"] = n / pd.Timedelta(freq).total_seconds()
    frame["path_diversity"] = frame["distinct_paths"] / n
    return frame


def _add_time_features(frame: pd.DataFrame) -> pd.DataFrame:
    hour = frame["window_start"].dt.hour
    frame["hour_sin"] = np.sin(2 * np.pi * hour / 24)
    frame["hour_cos"] = np.cos(2 * np.pi * hour / 24)
    frame["weekday"] = frame["window_start"].dt.dayofweek.astype("int8")
    frame["is_weekend"] = (frame["weekday"] >= 5).astype("int8")
    return frame


def _add_entity_history(frame: pd.DataFrame) -> pd.DataFrame:
    """Historial por IP usando solo ventanas anteriores (sin fuga temporal)."""
    frame = frame.sort_values(["entity", "window_start"], kind="stable").copy()
    grouped = frame.groupby("entity", sort=False)
    frame["ip_prior_windows"] = grouped.cumcount()
    cumulative = grouped["n_requests"].cumsum() - frame["n_requests"]
    frame["ip_prior_requests"] = cumulative
    prior_mean = cumulative / frame["ip_prior_windows"].where(frame["ip_prior_windows"] > 0)
    frame["ip_rate_ratio"] = (frame["n_requests"] / prior_mean).fillna(1.0).clip(upper=1_000.0)
    return frame


def _add_global_baseline(frame: pd.DataFrame) -> pd.DataFrame:
    """EWMA de la ventana anterior; ``shift(1)`` garantiza no mirar el futuro."""
    frame = frame.sort_values("window_start", kind="stable").copy()
    baseline = frame["n_requests"].ewm(span=60, adjust=False).mean().shift(1)
    frame["burst_ratio"] = (frame["n_requests"] / baseline).fillna(1.0).clip(upper=1_000.0)
    return frame


def _build_links(base: pd.DataFrame, frame: pd.DataFrame, level: str) -> pd.DataFrame:
    if level == "global":
        retained = frame.loc[:, ["window_start", "window_id"]]
        links = base.merge(retained, on="window_start", how="inner")
    else:
        retained = frame.loc[:, ["window_start", "entity", "window_id"]].rename(
            columns={"entity": "ip"}
        )
        links = base.merge(retained, on=["window_start", "ip"], how="inner")
    return (
        links.loc[:, ["window_id", "request_id"]]
        .sort_values(["window_id", "request_id"], kind="stable")
        .reset_index(drop=True)
    )


def numeric_fill(frame: pd.DataFrame, feature_cols: tuple[str, ...]) -> pd.DataFrame:
    """Rellena NaN de std/percentiles en ventanas con una sola petición."""
    frame = frame.copy()
    frame.loc[:, feature_cols] = frame.loc[:, feature_cols].fillna(0.0)
    return frame
