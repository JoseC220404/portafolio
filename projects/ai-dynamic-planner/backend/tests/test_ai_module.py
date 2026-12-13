import numpy as np
import pandas as pd
import pytest

from core.models import ProcessStage, Resource
from core.optimizer import generate_base_plan
from core.predictor import StageAIEstimator, generate_historical_data
from core.simulator import run_sensitivity_analysis


def _chain() -> list[ProcessStage]:
    return [
        ProcessStage("s1", "Lavado", 2, "r1"),
        ProcessStage("s2", "Corte", 3, "r1", previous_stage_id="s1"),
        ProcessStage("s3", "Ensamble", 2, "r2", previous_stage_id="s2"),
        ProcessStage("s4", "Empaque", 2, "r2", previous_stage_id="s3"),
    ]


def _resources() -> list[Resource]:
    return [Resource("r1", "Linea A", 1), Resource("r2", "Linea B", 1)]


@pytest.fixture(scope="module")
def model() -> StageAIEstimator:
    return StageAIEstimator(n_estimators=24).train_default(n_runs=300, seed=7)


def test_generate_historical_data_shape_y_senales():
    df = generate_historical_data(n_runs=500, seed=42)
    assert isinstance(df, pd.DataFrame)
    assert len(df) == 500
    assert {
        "batch_size",
        "resource_load",
        "base_duration",
        "base_waste_rate",
        "duration_real",
        "waste_real",
    } <= set(df.columns)
    low = df["resource_load"] < 1.0
    high = df["resource_load"] >= 1.2
    assert df.loc[high, "waste_real"].mean() > df.loc[low, "waste_real"].mean()
    assert df.loc[high, "duration_real"].mean() > df.loc[low, "duration_real"].mean()
    assert df["duration_real"].gt(0).all()
    assert df["waste_real"].between(0, 0.6).all()


def test_generate_historical_data_valida_n_runs():
    with pytest.raises(ValueError):
        generate_historical_data(n_runs=0)


def test_predictor_devuelve_media_e_incertidumbre(model: StageAIEstimator):
    pred = model.predict(batch_size=100, resource_load=1.3, base_duration=3, base_waste_rate=0.05)
    assert pred.duration_mean > 0
    assert pred.waste_mean >= 0
    assert pred.duration_std >= 0
    assert pred.waste_std >= 0
    assert set(pred.to_dict()) == {"duration_mean", "duration_std", "waste_mean", "waste_std"}

    # Mas carga -> mayor duracion y merma esperadas.
    low = model.predict(100, 0.6, 3, 0.05)
    high = model.predict(100, 1.4, 3, 0.05)
    assert high.duration_mean > low.duration_mean
    assert high.waste_mean > low.waste_mean


def test_sensitivity_analysis_estructura_y_metricas(model: StageAIEstimator):
    stages, resources = _chain(), _resources()
    result = run_sensitivity_analysis(
        stages, resources, target_demand=20, n_simulations=12, seed=3, estimator=model
    )
    base = generate_base_plan(stages, resources, target_demand=20)

    assert result["n_simulations"] == 12
    assert result["deadline"] == base.makespan
    assert 0.0 <= result["on_time_probability"] <= 1.0
    assert 0.0 <= result["expected_waste_rate"] < 1.0
    assert result["bottleneck"]["resource_id"] in {"r1", "r2"}
    assert result["bottleneck"]["name"] in {"Linea A", "Linea B"}
    assert result["deterministic"]["makespan"] == base.makespan
    assert result["ai_adjusted"]["makespan"] >= 0
    assert result["ai_adjusted"]["simulated_p90"] >= result["ai_adjusted"]["simulated_p50"]
    assert len(result["makespans"]) == 12
    assert all(isinstance(m, int) for m in result["makespans"])
    assert not np.isnan(result["ai_adjusted"]["simulated_std"])


def test_sensitivity_analysis_valida_parametros():
    with pytest.raises(ValueError):
        run_sensitivity_analysis(_chain(), _resources(), target_demand=10, n_simulations=0)
