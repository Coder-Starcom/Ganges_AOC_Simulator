"""Shared fixtures for Milestone 3 infrastructure tests."""

from __future__ import annotations

import copy

import pytest

from simulation.infrastructure.config import InfrastructureConfig
from simulation.infrastructure.facilities import FacilityCatalog


def infrastructure_dict() -> dict:
    return {
        "airport": {
            "code": "DEL",
            "name": "Indira Gandhi International Airport",
        },
        "starting_capital_inr": 10_000_000,
        "operating_cost_period_hours": 24,
        "initial_facilities": [
            {"facility_type": "check_in_counter", "units": 3},
            {"facility_type": "security_lane", "units": 1},
            {"facility_type": "gate", "units": 2},
            {"facility_type": "waiting_area", "units": 1},
        ],
    }


@pytest.fixture(scope="session")
def catalog() -> FacilityCatalog:
    return FacilityCatalog.load()


@pytest.fixture
def config() -> InfrastructureConfig:
    return InfrastructureConfig.from_dict(copy.deepcopy(infrastructure_dict()))


@pytest.fixture
def infrastructure(config, catalog):
    from simulation.infrastructure.manager import AirportInfrastructure

    return AirportInfrastructure.from_config(config, catalog)
