"""Shared test configuration and fixtures.

An empty DATABASE_URL keeps import tests from ever contacting a real database.
``database.config.load_dotenv`` does not override pre-existing environment values.
"""

import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("DATABASE_URL", "")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


@pytest.fixture(scope="session")
def project_root() -> Path:
    return PROJECT_ROOT


@pytest.fixture(scope="session")
def network():
    from simulation.airport.network import AirportNetwork

    return AirportNetwork.load()


@pytest.fixture(scope="session")
def normal_scenario():
    from simulation.scenario import Scenario

    return Scenario.load(PROJECT_ROOT / "data" / "scenarios" / "normal_demand.json")


@pytest.fixture(scope="session")
def normal_run(normal_scenario, network):
    from simulation.runner import run_scenario

    return run_scenario(normal_scenario, network=network)
