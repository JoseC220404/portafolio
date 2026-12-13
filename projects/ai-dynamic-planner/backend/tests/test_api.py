from fastapi.testclient import TestClient

from api.main import app
from api.schemas import DEFAULT_SCENARIO

client = TestClient(app)


def _payload(n_simulations: int = 5) -> dict:
    return {
        "stages": [s.model_dump() for s in DEFAULT_SCENARIO.stages],
        "resources": [r.model_dump() for r in DEFAULT_SCENARIO.resources],
        "target_demand": DEFAULT_SCENARIO.target_demand,
        "n_simulations": n_simulations,
        "seed": 11,
    }


def test_default_scenario():
    res = client.get("/api/default-scenario")
    assert res.status_code == 200
    data = res.json()
    assert data["target_demand"] == 500
    assert len(data["stages"]) == 6
    assert len(data["resources"]) == 4
    assert data["stages"][0]["previous_stage_id"] is None
    assert data["stages"][-1]["previous_stage_id"] == "envasado"


def test_plan_endpoint_devuelve_plan_y_sensibilidad():
    res = client.post("/api/plan", json=_payload())
    assert res.status_code == 200
    data = res.json()
    assert data["plan"]["makespan"] > 0
    assert len(data["plan"]["schedule"]) == 6
    assert data["plan"]["feasible"] is True
    sens = data["sensitivity"]
    assert sens["n_simulations"] == 5
    assert 0.0 <= sens["on_time_probability"] <= 1.0
    assert sens["bottleneck"]["resource_id"] in {"lavadora", "extractora", "pasteurizador", "envasadora"}
    assert sens["deterministic"]["makespan"] == data["plan"]["makespan"]
    assert sens["ai_adjusted"]["simulated_p90"] >= sens["ai_adjusted"]["simulated_p50"]
    assert len(sens["makespans"]) == 5


def test_replan_endpoint_devuelve_before_after_y_kpis():
    plan_data = client.post("/api/plan", json=_payload()).json()
    base_plan = plan_data["plan"]
    temperature = {
        **_payload(),
        "base_plan": base_plan,
        "disruption": {
            "start_period": base_plan["makespan"] // 2,
            "stage_id": "envasado",
            "delay_factor": 1.5,
            "new_resource_capacity": None,
        },
    }
    res = client.post("/api/replan", json=temperature)
    assert res.status_code == 200
    data = res.json()

    assert data["before"]["makespan"] == base_plan["makespan"]
    assert data["after"]["makespan"] >= data["before"]["makespan"]
    assert data["before"]["schedule"] == base_plan["schedule"]

    kpis = data["kpis"]
    assert kpis["makespan_delta"] == kpis["makespan_after"] - kpis["makespan_before"]
    assert kpis["makespan_delta"] >= 0
    assert kpis["bottleneck_before"] in {"lavadora", "extractora", "pasteurizador", "envasadora"}
    for rid in {"lavadora", "extractora", "pasteurizador", "envasadora"}:
        assert 0.0 <= kpis["utilization_before"][rid] <= 1.0
        assert 0.0 <= kpis["utilization_after"][rid] <= 1.0


def test_replan_con_etapa_inexistente_devuelve_400():
    plan_data = client.post("/api/plan", json=_payload(2)).json()
    bad = {
        **_payload(2),
        "base_plan": plan_data["plan"],
        "disruption": {"start_period": 5, "stage_id": "no-existe", "delay_factor": 1.2},
    }
    res = client.post("/api/replan", json=bad)
    assert res.status_code == 400


def test_plan_valida_demanda():
    bad = _payload(2)
    bad["target_demand"] = 0
    assert client.post("/api/plan", json=bad).status_code == 422
