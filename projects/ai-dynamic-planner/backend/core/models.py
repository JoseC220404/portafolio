"""Modelos de dominio puros del planificador (sin dependencias web)."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class Resource:
    """Recurso renovable con capacidad por periodo (unidades simultaneas)."""

    id: str
    name: str
    capacity_per_period: float = 1.0

    def __post_init__(self) -> None:
        if self.capacity_per_period <= 0:
            raise ValueError(f"Resource {self.id!r}: capacidad debe ser > 0")


@dataclass(slots=True)
class ProcessStage:
    """Etapa del proceso; encadenada a su predecesora via previous_stage_id."""

    id: str
    name: str
    base_duration: float
    required_resource: str
    base_waste_rate: float = 0.0
    previous_stage_id: str | None = None

    def __post_init__(self) -> None:
        if self.base_duration < 0:
            raise ValueError(f"ProcessStage {self.id!r}: duracion negativa")
        if not 0.0 <= self.base_waste_rate < 1.0:
            raise ValueError(f"ProcessStage {self.id!r}: waste_rate en [0, 1)")


@dataclass(slots=True)
class Disruption:
    """Evento que altera el plan en periodo_inicio."""

    start_period: int
    stage_id: str
    delay_factor: float = 1.0
    new_resource_capacity: float | None = None

    def __post_init__(self) -> None:
        if self.start_period < 0:
            raise ValueError("Disruption: periodo_inicio debe ser >= 0")
        if self.delay_factor <= 0:
            raise ValueError("Disruption: factor_retraso debe ser > 0")


@dataclass(slots=True)
class ScheduledStage:
    """Asignacion temporal de una etapa dentro de un plan."""

    stage_id: str
    resource_id: str
    start: int
    end: int
    duration: int
    frozen: bool = False

    def to_dict(self) -> dict:
        return {
            "stage_id": self.stage_id,
            "resource_id": self.resource_id,
            "start": self.start,
            "end": self.end,
            "duration": self.duration,
            "frozen": self.frozen,
        }


@dataclass(slots=True)
class Plan:
    """Resultado del planificador: etapas programadas + metricas."""

    entries: dict[str, ScheduledStage] = field(default_factory=dict)
    makespan: int = 0
    target_demand: float = 1.0
    objective: float = 0.0
    feasible: bool = True
    warnings: list[str] = field(default_factory=list)

    def as_list(self) -> list[dict]:
        items = sorted(self.entries.values(), key=lambda e: (e.start, e.stage_id))
        return [e.to_dict() for e in items]

    def to_dict(self) -> dict:
        return {
            "makespan": self.makespan,
            "target_demand": self.target_demand,
            "objective": round(self.objective, 4),
            "feasible": self.feasible,
            "warnings": list(self.warnings),
            "schedule": self.as_list(),
        }
