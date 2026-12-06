import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import pytest

from loggen import GenerationConfig, generate_dataset
from ml import (
    build_entity_windows,
    build_global_windows,
    prepare_dataset,
    train_anomaly_model,
)


@pytest.fixture(scope="session")
def dataset():
    """Dataset de 7 días con la configuración de portafolio."""
    return generate_dataset(GenerationConfig(days=7))


@pytest.fixture(scope="session")
def entity_set(dataset):
    return build_entity_windows(dataset.logs)


@pytest.fixture(scope="session")
def global_set(dataset):
    return build_global_windows(dataset.logs)


@pytest.fixture(scope="session")
def prepared_entity(entity_set):
    return prepare_dataset(entity_set.features)


@pytest.fixture(scope="session")
def trained_entity(prepared_entity):
    return train_anomaly_model(prepared_entity)
