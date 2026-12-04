import pytest
from fastapi.testclient import TestClient

from api.app import app, manager


@pytest.fixture()
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def game(client):
    response = client.post("/api/games", json={"scenario_id": "flight_normal"})
    assert response.status_code == 201
    return response.json()


def test_health_and_scenarios(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    scenarios = client.get("/api/scenarios").json()
    ids = {row["id"] for row in scenarios}
    assert "flight_normal" in ids
    assert "ideal_morning" in ids
    assert len(ids) == 6


def test_create_game_returns_initial_contract(game):
    assert game["status"] == "ready"
    assert game["clock_minutes"] == 0
    assert game["scenario"]["id"] == "flight_normal"
    assert game["metrics"] is None
    assert game["bottleneck"] is None
    assert game["economy"]["available_budget"] > 0
    assert {row["facility_type"] for row in game["facilities"]} >= {
        "check_in_counter",
        "security_lane",
        "gate",
        "waiting_area",
    }
    assert any(row["upgrade_supported"] for row in game["facilities"])
    assert all(row["facility_ids"] for row in game["facilities"])
    assert game["baseline"]["economy"]["available_budget"] > 0
    assert game["playback"] == {
        "arrived": 0,
        "post_security": 0,
        "boarded": 0,
        "in_processing": 0,
    }


def test_unknown_scenario_and_game(client):
    assert client.post("/api/games", json={"scenario_id": "nope"}).status_code == 400
    assert client.get("/api/games/does-not-exist").status_code == 404
    assert client.post(
        "/api/games/does-not-exist/simulate", json={"action": "start"}
    ).status_code == 404


def test_construct_valid_and_invalid_does_not_corrupt(client, game):
    before = game["economy"]["available_budget"]
    type_row = next(row for row in game["facilities"] if row["facility_type"] == "check_in_counter")
    units = type_row["units"]

    response = client.post(
        f"/api/games/{game['game_id']}/construct",
        json={"facility_type": "check_in_counter", "units": 2},
    )
    assert response.status_code == 200
    after = response.json()
    assert after["economy"]["available_budget"] < before
    row = next(r for r in after["facilities"] if r["facility_type"] == "check_in_counter")
    assert row["units"] == units + 2
    assert after["actions_log"][-1]["action"] == "construct"

    bad = client.post(
        f"/api/games/{game['game_id']}/construct",
        json={"facility_type": "security_lane", "units": 20},
    )
    assert bad.status_code == 400
    unchanged = client.get(f"/api/games/{game['game_id']}").json()
    assert unchanged["economy"]["available_budget"] == after["economy"]["available_budget"]
    assert next(
        r for r in unchanged["facilities"] if r["facility_type"] == "check_in_counter"
    )["units"] == units + 2


def test_preview_reports_cost_without_mutating(client, game):
    before = client.get(f"/api/games/{game['game_id']}").json()
    preview = client.post(
        f"/api/games/{game['game_id']}/actions/preview",
        json={"facility_type": "security_lane", "units": 1},
    )
    assert preview.status_code == 200
    body = preview.json()
    assert body["valid"] is True
    assert body["capex"] > 0
    assert body["available_budget_after"] == pytest.approx(
        body["available_budget"] - body["capex"]
    )
    after = client.get(f"/api/games/{game['game_id']}").json()
    assert after["facilities"] == before["facilities"]

    invalid = client.post(
        f"/api/games/{game['game_id']}/actions/preview",
        json={"facility_type": "security_lane", "units": 20},
    ).json()
    assert invalid["valid"] is False
    assert invalid["error"]


def test_upgrade_and_invalid_upgrade(client, game):
    row = next(r for r in game["facilities"] if r["upgrade_supported"])
    facility_id = row["facility_ids"][0]
    response = client.post(
        f"/api/games/{game['game_id']}/upgrade", json={"facility_id": facility_id}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["actions_log"][-1]["action"] == "upgrade"
    assert body["economy"]["available_budget"] < game["economy"]["available_budget"]

    assert client.post(
        f"/api/games/{game['game_id']}/upgrade", json={"facility_id": "NO-SUCH-ID"}
    ).status_code == 400


def test_simulation_controls_and_reset(client, game):
    game_id = game["game_id"]
    assert client.post(f"/api/games/{game_id}/simulate", json={"action": "pause"}).status_code == 400
    assert client.post(f"/api/games/{game_id}/simulate", json={"action": "advance"}).status_code == 400

    started = client.post(
        f"/api/games/{game_id}/simulate", json={"action": "start"}
    ).json()
    assert started["status"] == "running"
    assert started["metrics"] is not None
    assert started["metrics"]["flights"]["scheduled_flights"] == 13
    assert started["metrics"]["flow"]["passengers"]["admitted_to_processing"] > 0
    assert started["bottleneck"]["area"]
    initial_arrived = started["playback"]["arrived"]

    paused = client.post(f"/api/games/{game_id}/simulate", json={"action": "pause"}).json()
    assert paused["status"] == "paused"
    assert client.post(f"/api/games/{game_id}/simulate", json={"action": "advance"}).status_code == 400
    resumed = client.post(f"/api/games/{game_id}/simulate", json={"action": "resume"}).json()
    assert resumed["status"] == "running"

    advanced = client.post(
        f"/api/games/{game_id}/simulate", json={"action": "advance", "minutes": 120}
    ).json()
    assert advanced["clock_minutes"] == 120
    assert advanced["playback"]["arrived"] > initial_arrived
    assert advanced["playback"]["post_security"] >= advanced["playback"]["boarded"]

    completed = client.post(
        f"/api/games/{game_id}/simulate", json={"action": "advance", "minutes": 480}
    ).json()
    assert completed["status"] == "completed"
    assert completed["clock_minutes"] == 480
    assert completed["playback"]["boarded"] == completed["metrics"]["flights"]["boarded"]

    restarted = client.post(f"/api/games/{game_id}/simulate", json={"action": "start"}).json()
    assert restarted["status"] == "running"
    assert restarted["clock_minutes"] == 0
    assert restarted["metrics"] is not None

    reset = client.post(f"/api/games/{game_id}/simulate", json={"action": "reset"}).json()
    assert reset["status"] == "ready"
    assert reset["metrics"] is None
    assert reset["playback"]["arrived"] == 0
    assert reset["economy"] == game["economy"]
    assert reset["facilities"] == game["facilities"]
    assert client.post(
        f"/api/games/{game_id}/simulate", json={"action": "advance"}
    ).status_code == 400


def test_construction_invalidates_previous_run(client, game):
    game_id = game["game_id"]
    client.post(f"/api/games/{game_id}/simulate", json={"action": "start"})
    response = client.post(
        f"/api/games/{game_id}/construct",
        json={"facility_type": "security_lane", "units": 1},
    ).json()
    assert response["status"] == "ready"
    assert response["metrics"] is None
    assert response["clock_minutes"] == 0


def test_request_validation(client, game):
    base = f"/api/games/{game['game_id']}"
    assert client.post(base + "/construct", json={"facility_type": "gate", "units": 0}).status_code == 422
    assert client.post(base + "/construct", json={"units": 1}).status_code == 422
    assert client.post(base + "/construct", json={"facility_type": "nope", "units": 1}).status_code == 400
    assert client.post(base + "/simulate", json={"action": "jump"}).status_code == 422
    assert client.post(base + "/simulate", json={"action": "advance", "minutes": 0}).status_code == 422


def test_websocket_sends_current_snapshot_and_updates(client, game):
    game_id = game["game_id"]
    with client.websocket_connect(f"/ws/games/{game_id}") as websocket:
        initial = websocket.receive_json()
        assert initial["game_id"] == game_id
        assert initial["status"] == "ready"
        client.post(f"/api/games/{game_id}/simulate", json={"action": "start"})
        updated = websocket.receive_json()
        assert updated["game_id"] == game_id
        assert updated["status"] == "running"


def test_manager_holds_independent_sessions():
    first = manager.create("flight_normal")
    second = manager.create("flight_gate_constrained")
    assert first.game_id != second.game_id
    assert first.snapshot()["scenario"]["id"] != second.snapshot()["scenario"]["id"]
