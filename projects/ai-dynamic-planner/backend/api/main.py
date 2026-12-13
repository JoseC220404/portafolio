"""API FastAPI del planificador dinamico (capa delgada sobre core/)."""
from __future__ import annotations

from collections import defaultdict

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from core.models import Plan, Resource
from core.optimizer import generate_base_plan, replan
from core.simulator import run_sensitivity_analysis

from .schemas import (
    DEFAULT_SCENARIO,
    DefaultScenarioOut,
    PlanRequest,
    PlanResponse,
    ReplanRequest,
    ReplanResponse,
    PlanOut,
    ReplanKpis,
    SensitivityOut,
)

app = FastAPI(
    title="AI Dynamic Planner API",
    version="0.3.0",
    description="Planificacion RCPSP + IA predictiva y replanificacion ante disrupciones.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _utilization(plan: Plan, resources: list[Resource]) -> dict[str, float]:
    if plan.makespan <= 0:
        return {r.id: 0.0 for r in resources}
    busy: dict[str, int] = defaultdict(int)
    for entry in plan.entries.values():
        busy[entry.resource_id] += entry.duration
    return {
        r.id: round(min(1.0, busy[r.id] / (plan.makespan * r.capacity_per_period)), 4)
        for r in resources
    }


def _bottleneck(utilization: dict[str, float]) -> str | None:
    if not utilization or max(utilization.values()) <= 0:
        return None
    return max(utilization, key=lambda rid: utilization[rid])


@app.get("/api/default-scenario", response_model=DefaultScenarioOut)
def get_default_scenario() -> DefaultScenarioOut:
    return DEFAULT_SCENARIO


@app.post("/api/plan", response_model=PlanResponse)
def create_plan(request: PlanRequest) -> PlanResponse:
    stages = [s.to_core() for s in request.stages]
    resources = [r.to_core() for r in request.resources]
    try:
        plan = generate_base_plan(stages, resources, request.target_demand)
        sensitivity = run_sensitivity_analysis(
            stages,
            resources,
            request.target_demand,
            n_simulations=request.n_simulations,
            seed=request.seed,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return PlanResponse(plan=PlanOut.from_core(plan), sensitivity=SensitivityOut(**sensitivity))


@app.post("/api/replan", response_model=ReplanResponse)
def create_replan(request: ReplanRequest) -> ReplanResponse:
    stages = [s.to_core() for s in request.stages]
    resources = [r.to_core() for r in request.resources]
    base_plan = request.base_plan.to_core()
    try:
        new_plan = replan(
            base_plan,
            request.disruption.to_core(),
            stages,
            resources,
            target_demand=request.target_demand,
            penalty_weight=request.penalty_weight,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    util_before = _utilization(base_plan, resources)
    util_after = _utilization(new_plan, resources)
    kpis = ReplanKpis(
        makespan_before=base_plan.makespan,
        makespan_after=new_plan.makespan,
        makespan_delta=new_plan.makespan - base_plan.makespan,
        makespan_delta_pct=round(
            (new_plan.makespan - base_plan.makespan) / base_plan.makespan * 100, 2
        )
        if base_plan.makespan
        else 0.0,
        utilization_before=util_before,
        utilization_after=util_after,
        utilization_delta={
            rid: round(util_after[rid] - util_before[rid], 4) for rid in util_before
        },
        bottleneck_before=_bottleneck(util_before),
        bottleneck_after=_bottleneck(util_after),
    )
    return ReplanResponse(
        before=PlanOut.from_core(base_plan),
        after=PlanOut.from_core(new_plan),
        kpis=kpis,
    )
