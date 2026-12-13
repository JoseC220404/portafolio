import pytest

from core.models import Disruption, ProcessStage, Resource
from core.optimizer import generate_base_plan, replan


def _chain() -> list[ProcessStage]:
    return [
        ProcessStage("s1", "Lavado", 2, "r1"),
        ProcessStage("s2", "Corte", 3, "r1", previous_stage_id="s1"),
        ProcessStage("s3", "Ensamble", 2, "r2", previous_stage_id="s2"),
        ProcessStage("s4", "Empaque", 2, "r2", previous_stage_id="s3"),
    ]


def _resources() -> list[Resource]:
    return [Resource("r1", "Linea A", 1), Resource("r2", "Linea B", 1)]


def _assert_capacity(plan, resources) -> None:
    caps = {r.id: r.capacity_per_period for r in resources}
    end = max(e.end for e in plan.entries.values())
    for t in range(end):
        for rid, cap in caps.items():
            busy = sum(
                1
                for e in plan.entries.values()
                if e.resource_id == rid and e.start <= t < e.end
            )
            assert busy <= cap, f"periodo {t}: {rid} excede capacidad {cap}"


def test_base_plan_respeta_precedencia_y_capacidad():
    plan = generate_base_plan(_chain(), _resources(), target_demand=1)
    assert plan.makespan == 9
    assert plan.entries["s1"].start == 0
    assert plan.entries["s2"].start >= plan.entries["s1"].end
    _assert_capacity(plan, _resources())


def test_replan_retraso_etapa_2_congela_ejecutadas():
    stages, resources = _chain(), _resources()
    base = generate_base_plan(stages, resources, target_demand=1)

    disruption = Disruption(start_period=2, stage_id="s2", delay_factor=2.0)
    new = replan(base, disruption, stages, resources, target_demand=1)

    # s1 ya estaba ejecutada: se congela intacta.
    assert new.entries["s1"].frozen is True
    assert (new.entries["s1"].start, new.entries["s1"].end) == (0, 2)
    # s2 dura 3 * 2 = 6 y arranca tras s1.
    assert new.entries["s2"].duration == 6
    assert new.entries["s2"].start == 2
    assert new.entries["s3"].start >= new.entries["s2"].end
    assert new.entries["s4"].start >= new.entries["s3"].end
    # No puede terminar antes que el plan base y respeta capacidades.
    assert new.makespan == 12 > base.makespan
    assert new.objective > 0
    _assert_capacity(new, resources)


def test_recursos_compartidos_no_solapan():
    stages = [
        ProcessStage("a", "Tarea A", 2, "r1"),
        ProcessStage("b", "Tarea B", 2, "r1"),
    ]
    plan = generate_base_plan(stages, _resources(), target_demand=1)
    a, b = plan.entries["a"], plan.entries["b"]
    assert a.end <= b.start or b.end <= a.start
    assert plan.makespan == 4


def test_capacidad_invalida_en_replan():
    stages, resources = _chain(), _resources()
    base = generate_base_plan(stages, resources, target_demand=1)
    bad = Disruption(start_period=2, stage_id="s2", new_resource_capacity=0.5)
    with pytest.raises(ValueError):
        replan(base, bad, stages, resources, target_demand=1)
