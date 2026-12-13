"""Esquemas Pydantic de la API (adaptadores; sin logica de dominio)."""
from __future__ import annotations

from pydantic import BaseModel, Field

from core.models import Disruption, Plan, ProcessStage, Resource, ScheduledStage


class ResourceSchema(BaseModel):
    id: str
    name: str
    capacity_per_period: float = Field(default=1.0, gt=0)

    def to_core(self) -> Resource:
        return Resource(**self.model_dump())


class StageSchema(BaseModel):
    id: str
    name: str
    base_duration: float = Field(ge=0)
    required_resource: str
    base_waste_rate: float = Field(default=0.0, ge=0, lt=1)
    previous_stage_id: str | None = None

    def to_core(self) -> ProcessStage:
        return ProcessStage(**self.model_dump())


class DisruptionSchema(BaseModel):
    start_period: int = Field(ge=0)
    stage_id: str
    delay_factor: float = Field(default=1.0, gt=0)
    new_resource_capacity: float | None = Field(default=None, ge=1)

    def to_core(self) -> Disruption:
        return Disruption(**self.model_dump())


class ScheduledStageOut(BaseModel):
    stage_id: str
    resource_id: str
    start: int
    end: int
    duration: int
    frozen: bool = False


class PlanOut(BaseModel):
    makespan: int
    target_demand: float
    objective: float = 0.0
    feasible: bool = True
    warnings: list[str] = Field(default_factory=list)
    schedule: list[ScheduledStageOut] = Field(default_factory=list)

    @classmethod
    def from_core(cls, plan: Plan) -> "PlanOut":
        return cls(**plan.to_dict())


class PlanIn(BaseModel):
    """Plan base devuelto por /api/plan (acepta el objeto completo)."""

    makespan: int = Field(ge=0)
    target_demand: float = Field(gt=0)
    objective: float = 0.0
    feasible: bool = True
    warnings: list[str] = Field(default_factory=list)
    schedule: list[ScheduledStageOut] = Field(min_length=1)

    def to_core(self) -> Plan:
        entries = {
            item.stage_id: ScheduledStage(**item.model_dump()) for item in self.schedule
        }
        return Plan(
            entries=entries,
            makespan=self.makespan,
            target_demand=self.target_demand,
            objective=self.objective,
            feasible=self.feasible,
            warnings=list(self.warnings),
        )


class DefaultScenarioOut(BaseModel):
    name: str
    description: str
    target_demand: float
    resources: list[ResourceSchema]
    stages: list[StageSchema]


class PlanRequest(BaseModel):
    stages: list[StageSchema] = Field(min_length=1)
    resources: list[ResourceSchema] = Field(min_length=1)
    target_demand: float = Field(gt=0)
    n_simulations: int = Field(default=50, ge=1, le=1000)
    seed: int = 42


class BottleneckOut(BaseModel):
    resource_id: str | None
    name: str | None
    utilization: float


class DeterministicOut(BaseModel):
    makespan: int


class AIAdjustedOut(BaseModel):
    makespan: int
    delta_vs_deterministic: int
    simulated_mean: float
    simulated_p50: float
    simulated_p90: float
    simulated_std: float
    schedule: list[ScheduledStageOut]


class SensitivityOut(BaseModel):
    n_simulations: int
    deadline: int
    on_time_probability: float
    expected_waste_rate: float
    bottleneck: BottleneckOut
    deterministic: DeterministicOut
    ai_adjusted: AIAdjustedOut
    makespans: list[int]


class PlanResponse(BaseModel):
    plan: PlanOut
    sensitivity: SensitivityOut


class ReplanRequest(BaseModel):
    stages: list[StageSchema] = Field(min_length=1)
    resources: list[ResourceSchema] = Field(min_length=1)
    target_demand: float = Field(gt=0)
    base_plan: PlanIn
    disruption: DisruptionSchema
    penalty_weight: float = Field(default=1.0, ge=0)


class ReplanKpis(BaseModel):
    makespan_before: int
    makespan_after: int
    makespan_delta: int
    makespan_delta_pct: float
    utilization_before: dict[str, float]
    utilization_after: dict[str, float]
    utilization_delta: dict[str, float]
    bottleneck_before: str | None
    bottleneck_after: str | None


class ReplanResponse(BaseModel):
    before: PlanOut
    after: PlanOut
    kpis: ReplanKpis


# Escenario por defecto: planta de envasado de jugo citrico (periodos = horas).
DEFAULT_SCENARIO = DefaultScenarioOut(
    name="Planta de envasado de jugo citrico",
    description=(
        "Linea de 6 etapas con 4 recursos renovables. Demanda objetivo 500 lotes; "
        "las capacidades y mermas reflejan una operacion realista de dos turnos."
    ),
    target_demand=500,
    resources=[
        ResourceSchema(id="lavadora", name="Lavadora industrial", capacity_per_period=1),
        ResourceSchema(id="extractora", name="Extractora centrifuga", capacity_per_period=2),
        ResourceSchema(id="pasteurizador", name="Pasteurizador HTST", capacity_per_period=1),
        ResourceSchema(id="envasadora", name="Envasadora aseptica", capacity_per_period=1),
    ],
    stages=[
        StageSchema(
            id="lavado", name="Recepcion y lavado", base_duration=0.018,
            required_resource="lavadora", base_waste_rate=0.02,
        ),
        StageSchema(
            id="extraccion", name="Extraccion de jugo", base_duration=0.030,
            required_resource="extractora", base_waste_rate=0.05,
            previous_stage_id="lavado",
        ),
        StageSchema(
            id="filtrado", name="Filtrado y clarificado", base_duration=0.012,
            required_resource="extractora", base_waste_rate=0.01,
            previous_stage_id="extraccion",
        ),
        StageSchema(
            id="pasteurizado", name="Pasteurizacion", base_duration=0.020,
            required_resource="pasteurizador", base_waste_rate=0.02,
            previous_stage_id="filtrado",
        ),
        StageSchema(
            id="envasado", name="Envasado aseptico", base_duration=0.028,
            required_resource="envasadora", base_waste_rate=0.03,
            previous_stage_id="pasteurizado",
        ),
        StageSchema(
            id="etiquetado", name="Etiquetado y paletizado", base_duration=0.010,
            required_resource="envasadora", base_waste_rate=0.01,
            previous_stage_id="envasado",
        ),
    ],
)
