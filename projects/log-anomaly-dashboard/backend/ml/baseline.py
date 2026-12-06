"""Baseline EWMA por entidad para comparar con Isolation Forest.

Para cada señal calcula media y desviación EWMA con ``shift(1)``: la ventana que
se evalúa nunca entra en su propia media. El score es el máximo z-score entre
``n_requests`` y ``ratio_5xx``. Si la historia es constante, cualquier desviación
se lleva al tope ``clip``; así un primer 5xx no se pierde por dividir entre cero.

No usa etiquetas y respeta el orden temporal: modificar una ventana futura no
cambia los scores anteriores.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

DEFAULT_SIGNALS: tuple[str, ...] = ("n_requests", "ratio_5xx")
DEFAULT_SPAN = 60
DEFAULT_CLIP = 10.0


def _zscore_pasado(
    values: pd.Series, span: int, min_periods: int, clip: float
) -> pd.Series:
    mean = values.ewm(span=span, adjust=False, min_periods=min_periods).mean().shift(1)
    std = values.ewm(span=span, adjust=False, min_periods=min_periods).std().shift(1)
    deviation = (values - mean).abs().fillna(0.0)
    std = std.fillna(0.0).clip(lower=0.0)
    z = deviation / std.where(std > 0)
    z = z.where(std > 0, other=np.where(deviation > 0, clip, 0.0))
    return z.fillna(0.0).clip(lower=0.0, upper=clip)


def ewma_baseline_frame(
    labeled: pd.DataFrame,
    signals: tuple[str, ...] = DEFAULT_SIGNALS,
    span: int = DEFAULT_SPAN,
    min_periods: int = 2,
    clip: float = DEFAULT_CLIP,
    entity_col: str = "entity",
) -> pd.DataFrame:
    """Devuelve ``score`` y un z-score por señal, alineados con ``labeled``."""
    required = {entity_col, "window_start", *signals}
    missing = required - set(labeled.columns)
    if missing:
        raise ValueError(f"faltan columnas para baseline: {sorted(missing)}")
    if span < 1:
        raise ValueError("span debe ser >= 1")
    if clip <= 0:
        raise ValueError("clip debe ser > 0")

    ordered = labeled.loc[:, [entity_col, "window_start", *signals]].sort_values(
        [entity_col, "window_start"], kind="stable"
    )
    grouped = ordered.groupby(entity_col, sort=False)
    result = pd.DataFrame(index=ordered.index)
    z_columns: list[str] = []
    for signal in signals:
        column = f"z_{signal}"
        z_columns.append(column)
        result[column] = grouped[signal].transform(
            lambda series: _zscore_pasado(series, span, min_periods, clip)
        )
    result["score"] = result[z_columns].max(axis=1)
    return result.reindex(labeled.index)


def baseline_scores(
    labeled: pd.DataFrame,
    signals: tuple[str, ...] = DEFAULT_SIGNALS,
    span: int = DEFAULT_SPAN,
    min_periods: int = 2,
    clip: float = DEFAULT_CLIP,
    entity_col: str = "entity",
) -> np.ndarray:
    """Score EWMA como vector alineado con las filas de ``labeled``."""
    frame = ewma_baseline_frame(
        labeled,
        signals=signals,
        span=span,
        min_periods=min_periods,
        clip=clip,
        entity_col=entity_col,
    )
    return frame["score"].to_numpy(dtype=np.float64)
