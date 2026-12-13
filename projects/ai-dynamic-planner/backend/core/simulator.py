"""Monte Carlo con IA: sensibilidad de plazos, cuello de botella y plan ajustado."""
from __future__ import annotations

from functools import lru_cache
from math import prod
from typing import Any

import numpy as np

from .models import Plan, ProcessStage, Resource
from .optimizer import generate_base_plan
from .predictor import StageAIEstimator


@lru_cache(maxsize=1)
def _default_estimator() -> StageAIEstimator:
    return StageAIEstimator.train_default()


def _predicted_stage(stage: ProcessStage, unit_duration: float) -> ProcessStage:
    """Etapa con duracion unitaria predicha; el SSGS la escala por demanda."""
    return ProcessStage(
        id=stage.id,
        name=stage.name,
        base_duration=max(0.0, unit_duration),
        required_resource=stage.required_resource,
        base_waste_rate=0.0,
        previous_stage_id=stage.previous_stage_id,
    )


def _resource_utilization(plan: Plan, resources: list[Resource]) -> dict[str, float]:
    caps = {r.id: r.capacity_per_period for r in resources}
    busy: dict[str, int] = {rid: 0 for rid in caps}
    for entry in plan.entries.values():
        busy[entry.resource_id] += entry.duration
    if plan.makespan <= 0:
        return {rid: 0.0 for rid in caps}
    return {rid: min(1.0, busy[rid] / (plan.makespan * caps[rid])) for rid in caps}


def run_sensitivity_analysis(
    stages: list[ProcessStage],
    resources: list[Resource],
    target_demand: float,
    n_simulations: int = 50,
    seed: int = 42,
    estimator: StageAIEstimator | None = None,
) -> dict[str, Any]:
    """Simula carga/lote con el modelo IA y compara plan determinista vs ajustado."""
    if n_simulations < 1:
        raise ValueError("n_simulations debe ser >= 1")
    if target_demand <= 0:
        raise ValueError("target_demand debe ser > 0")
    model = estimator or _default_estimator()
    rng = np.random.default_rng(seed)

    deterministic = generate_base_plan(stages, resources, target_demand)
    makespans: list[int] = []
    util_sum: dict[str, float] = {r.id: 0.0 for r in resources}
    yields: list[float] = []

    for _ in range(n_simulations):
        sim_stages: list[ProcessStage] = []
        stage_yield = 1.0
        for stage in stages:
            batch = max(1.0, target_demand * float(rng.lognormal(0.0, 0.12)))
            load = float(np.clip(rng.normal(1.0, 0.18), 0.30, 1.60))
            pred = model.predict_stage(stage, batch_size=batch, resource_load=load)
            sim_stages.append(_predicted_stage(stage, pred.duration_mean))
            stage_yield *= 1.0 - pred.waste_mean
        sim_plan = generate_base_plan(sim_stages, resources, batch)
        makespans.append(sim_plan.makespan)
        yields.append(stage_yield)
        for rid, util in _resource_utilization(sim_plan, resources).items():
            util_sum[rid] += util

    # Plan ajustado por IA con condiciones nominales (lote = demanda, carga = 1.0).
    nominal_stages = [
        _predicted_stage(
            stage,
            model.predict_stage(
                stage, batch_size=target_demand, resource_load=1.0
            ).duration_mean,
        )
        for stage in stages
    ]
    nominal = generate_base_plan(nominal_stages, resources, target_demand)

    arr = np.asarray(makespans, dtype=float)
    on_time = float(np.mean(arr <= deterministic.makespan))
    names = {r.id: r.name for r in resources}
    bottleneck_id = max(util_sum, key=lambda rid: util_sum[rid])

    return {
        "n_simulations": n_simulations,
        "deadline": deterministic.makespan,
        "on_time_probability": round(on_time, 4),
        "expected_waste_rate": round(1.0 - float(np.mean(yields)), 4),
        "bottleneck": {
            "resource_id": bottleneck_id,
            "name": names[bottleneck_id],
            "utilization": round(util_sum[bottleneck_id] / n_simulations, 4),
        },
        "deterministic": {"makespan": deterministic.makespan, "schedule": deterministic.as_list()},
        "ai_adjusted": {
            "makespan": nominal.makespan,
            "delta_vs_deterministic": nominal.makespan - deterministic.makespan,
            "simulated_mean": round(float(arr.mean()), 2),
            "simulated_p50": round(float(np.percentile(arr, 50)), 2),
            "simulated_p90": round(float(np.percentile(arr, 90)), 2),
            "simulated_std": round(float(arr.std(ddof=1)) if n_simulations > 1 else 0.0, 2),
            "schedule": nominal.as_list(),
        },
        "makespans": makespans,
    }
