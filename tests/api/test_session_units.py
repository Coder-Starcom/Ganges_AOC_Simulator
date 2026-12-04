import pytest

from api.sessions import GameError, GameSessionManager
from simulation.infrastructure.facilities import FacilityType


@pytest.fixture(scope="module")
def manager():
    return GameSessionManager()


@pytest.fixture(scope="module")
def session(manager):
    return manager.create("flight_normal")


def test_session_starts_ready_with_initial_state(session):
    snapshot = session.snapshot()
    assert snapshot["status"] == "ready"
    assert snapshot["baseline"]["economy"]["capital_spent"] == 0


def test_deterministic_metrics_for_same_infrastructure(manager):
    first = manager.create("flight_normal")
    second = manager.create("flight_normal")
    first.simulate("start")
    second.simulate("start")
    assert first.result.summary["boarding_fingerprint"] == second.result.summary["boarding_fingerprint"]
    assert first.snapshot()["metrics"] == second.snapshot()["metrics"]


def test_simulation_does_not_mutate_infrastructure(session):
    before = session.infrastructure.to_dict()
    session.simulate("reset")
    session.simulate("start")
    assert session.infrastructure.to_dict() == before


def test_invalid_upgrade_keeps_state(session):
    before = session.snapshot()
    with pytest.raises(GameError):
        session.upgrade("NOT-A-FACILITY")
    assert session.snapshot()["facilities"] == before["facilities"]
    assert session.snapshot()["economy"] == before["economy"]


def test_catalog_and_facility_ids_are_stable(session):
    snapshot = session.snapshot()
    catalog_types = {row["facility_type"] for row in snapshot["catalog"]}
    assert {item.value for item in FacilityType} == catalog_types
    for row in snapshot["facilities"]:
        assert row["units"] == len(row["facility_ids"])
