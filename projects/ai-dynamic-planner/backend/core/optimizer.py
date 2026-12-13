"""Motor de planificacion RCPSP (recursos renovables, demanda unitaria).

Estrategia: Serial Schedule Generation Scheme (SSGS) con multiples reglas de
prioridad; se evalua el objetivo y se conserva la mejor solucion. No depende de
scipy: el problema se resuelve exacto para cadenas y heuristico para redes.
"""
from __future__ import annotations

from math import ceil
from typing import Callable

from .models import Disruption, Plan, ProcessStage, Resource, ScheduledStage

_EPS = 1e-9


def _validate(stages: list[ProcessStage], resources: list[Resource]) -> None:
    stage_ids = {s.id for s in stages}
    res_ids = {r.id for r in resources}
    if len(stage_ids) != len(stages):
        raise ValueError("IDs de etapa duplicados")
    for s in stages:
        if s.previous_stage_id is not None and s.previous_stage_id not in stage_ids:
            raise ValueError(f"Etapa {s.id!r}: predecesora inexistente {s.previous_stage_id!r}")
        if s.required_resource not in res_ids:
            raise ValueError(f"Etapa {s.id!r}: recurso inexistente {s.required_resource!r}")


def _topological_order(
    stages: list[ProcessStage],
    priority: Callable[[str], float] | None = None,
) -> list[str]:
    """Orden topologico (Kahn) con desempate opcional; detecta ciclos."""
    by_id = {s.id: s for s in stages}
    children: dict[str, list[str]] = {s.id: [] for s in stages}
    indegree: dict[str, int] = {s.id: 0 for s in stages}
    for s in stages:
        if s.previous_stage_id is not None:
            children[s.previous_stage_id].append(s.id)
            indegree[s.id] += 1
    ready = [sid for sid, deg in indegree.items() if deg == 0]
    order: list[str] = []
    while ready:
        if priority is not None:
            ready.sort(key=priority)
        sid = ready.pop(0)
        order.append(sid)
        for child in children[sid]:
            indegree[child] -= 1
            if indegree[child] == 0:
                ready.append(child)
    if len(order) != len(by_id):
        raise ValueError("Ciclo de precedencias detectado")
    return order


def _effective_duration(stage: ProcessStage, target_demand: float) -> int:
    """Periodos discretos: el trabajo crece con la demanda y la merma (rework)."""
    units = target_demand / (1.0 - stage.base_waste_rate)
    return max(0, ceil(stage.base_duration * units - _EPS))


def _earliest_slot(usage: list[float], est: int, dur: int, cap: float, horizon: int) -> int:
    """Primer periodo >= est con capacidad libre en toda la ventana [t, t+dur)."""
    t = max(0, est)
    while t + dur <= horizon:
        if all(usage[k] + 1.0 <= cap + _EPS for k in range(t, t + dur)):
            return t
        t += 1
    raise RuntimeError("Horizonte insuficiente (no deberia ocurrir: existe plan serie)")


def _schedule(
    order: list[str],
    stage_by_id: dict[str, ProcessStage],
    durations: dict[str, int],
    caps: dict[str, float],
    start_offset: int,
    horizon: int,
    frozen: dict[str, ScheduledStage],
) -> dict[str, ScheduledStage]:
    entries: dict[str, ScheduledStage] = dict(frozen)
    usage: dict[str, list[float]] = {rid: [0.0] * horizon for rid in caps}
    for e in frozen.values():
        for k in range(e.start, min(e.end, horizon)):
            usage[e.resource_id][k] += 1.0
    for sid in order:
        if sid in frozen:
            continue
        st = stage_by_id[sid]
        dur = durations[sid]
        est = start_offset
        pred = st.previous_stage_id
        if pred is not None and pred in entries:
            est = max(est, entries[pred].end)
        cap = caps[st.required_resource]
        if cap + _EPS < 1.0:
            raise ValueError(f"Recurso {st.required_resource!r}: capacidad < 1 no admite etapas")
        t = _earliest_slot(usage[st.required_resource], est, dur, cap, horizon)
        entries[sid] = ScheduledStage(
            stage_id=sid,
            resource_id=st.required_resource,
            start=t,
            end=t + dur,
            duration=dur,
        )
        for k in range(t, t + dur):
            usage[st.required_resource][k] += 1.0
    return entries


def _makespan(entries: dict[str, ScheduledStage]) -> int:
    return max((e.end for e in entries.values()), default=0)


def _plan_from(entries, demand: float, objective: float, warnings: list[str]) -> Plan:
    return Plan(
        entries=entries,
        makespan=_makespan(entries),
        target_demand=demand,
        objective=objective,
        feasible=True,
        warnings=warnings,
    )


def _priority_variants(
    stages: list[ProcessStage],
    durations: dict[str, int],
    base_start: dict[str, int],
) -> list[list[str]]:
    """Variantes topologicas con distintas reglas de prioridad (SSGS)."""
    return [
        _topological_order(stages),
        _topological_order(stages, priority=lambda s: (-durations[s], s)),
        _topological_order(stages, priority=lambda s: (base_start.get(s, 0), s)),
    ]


def generate_base_plan(
    stages: list[ProcessStage],
    resources: list[Resource],
    target_demand: float = 1.0,
) -> Plan:
    """Plan base: minimiza makespan con SSGS y multiples prioridades.

    Returns un Plan con entradas {stage_id: ScheduledStage}, makespan y objetivo
    (makespan, al no existir plan previo).
    """
    _validate(stages, resources)
    if target_demand <= 0:
        raise ValueError("target_demand debe ser > 0")
    stage_by_id = {s.id: s for s in stages}
    caps = {r.id: float(r.capacity_per_period) for r in resources}
    durations = {s.id: _effective_duration(s, target_demand) for s in stages}
    horizon = sum(durations.values()) + 1

    best: dict[str, ScheduledStage] | None = None
    best_ms = None
    for variant in _priority_variants(stages, durations, {}):
        entries = _schedule(variant, stage_by_id, durations, caps, 0, horizon, {})
        ms = _makespan(entries)
        if best_ms is None or ms < best_ms:
            best, best_ms = entries, ms
    assert best is not None
    return _plan_from(best, target_demand, float(best_ms), [])


def replan(
    base_plan: Plan,
    disruption: Disruption,
    stages: list[ProcessStage],
    resources: list[Resource],
    target_demand: float = 1.0,
    penalty_weight: float = 1.0,
) -> Plan:
    """Replanificacion incremental: congela lo ejecutado y reoptimiza el resto.

    Objetivo = suma de retrasos de etapas no congeladas
             + penalty_weight * exceso de makespan vs plan base.
    """
    _validate(stages, resources)
    if disruption.stage_id not in {s.id for s in stages}:
        raise ValueError(f"Etapa de disrupcion inexistente {disruption.stage_id!r}")

    stage_by_id = {s.id: s for s in stages}
    caps = {r.id: float(r.capacity_per_period) for r in resources}
    durations = {s.id: _effective_duration(s, target_demand) for s in stages}

    # El retraso se aplica sobre la etapa afectada.
    affected = durations[disruption.stage_id]
    durations[disruption.stage_id] = max(0, ceil(affected * disruption.delay_factor - _EPS))

    if disruption.new_resource_capacity is not None:
        if disruption.new_resource_capacity < 1:
            raise ValueError("new_resource_capacity debe ser >= 1")
        rid = stage_by_id[disruption.stage_id].required_resource
        caps[rid] = float(disruption.new_resource_capacity)

    frozen = {
        sid: ScheduledStage(
            stage_id=e.stage_id,
            resource_id=e.resource_id,
            start=e.start,
            end=e.end,
            duration=e.duration,
            frozen=True,
        )
        for sid, e in base_plan.entries.items()
        if e.end <= disruption.start_period
    }
    horizon = (
        max([disruption.start_period, base_plan.makespan] + [e.end for e in frozen.values()])
        + sum(d for sid, d in durations.items() if sid not in frozen)
        + 2
    )
    base_start = {sid: e.start for sid, e in base_plan.entries.items()}
    base_end = {sid: e.end for sid, e in base_plan.entries.items()}

    best_entries: dict[str, ScheduledStage] | None = None
    best_obj = None
    warnings: list[str] = []
    for variant in _priority_variants(stages, durations, base_start):
        try:
            entries = _schedule(
                variant, stage_by_id, durations, caps, disruption.start_period, horizon, frozen
            )
        except ValueError as exc:  # recurso sin capacidad suficiente
            warnings.append(str(exc))
            continue
        delay = sum(
            max(0, e.end - base_end.get(sid, e.end))
            for sid, e in entries.items()
            if sid not in frozen
        )
        span_excess = max(0, _makespan(entries) - base_plan.makespan)
        obj = float(delay) + penalty_weight * float(span_excess)
        if best_obj is None or obj < best_obj:
            best_entries, best_obj = entries, obj
    if best_entries is None:
        raise ValueError("Replanificacion infactible: " + "; ".join(warnings))

    return _plan_from(best_entries, target_demand, best_obj or 0.0, warnings)
