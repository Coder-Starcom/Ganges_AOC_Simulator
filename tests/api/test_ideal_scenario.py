from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import api.app as api_app
from api.app import app


@pytest.fixture()
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_scenario_list_exposes_the_real_schedule(client):
    rows = client.get("/api/scenarios").json()
    ideal = next(row for row in rows if row["id"] == "ideal_morning")

    assert ideal["name"] == "05:30 - The First Wave"
    assert ideal["starting_capital_inr"] == 25_000_000
    assert ideal["duration_hours"] == 8
    assert ideal["initial_facilities"] == [
        {"facility_type": "check_in_counter", "units": 3},
        {"facility_type": "security_lane", "units": 1},
        {"facility_type": "gate", "units": 5},
        {"facility_type": "waiting_area", "units": 2},
    ]
    assert len(ideal["flights"]) == 8
    first = ideal["flights"][0]
    assert first["flight_id"] == "GA101"
    assert first["destination"] == "BLR"
    assert first["scheduled_departure"] == "2026-06-01T06:40:00+00:00"
    assert first["seat_capacity"] == 200
    assert ideal["flights"][-1]["scheduled_departure"] == "2026-06-01T08:25:00+00:00"


def test_ideal_game_starts_from_the_committed_scenario(client):
    response = client.post("/api/games", json={"scenario_id": "ideal_morning"})
    assert response.status_code == 201
    game = response.json()

    assert game["scenario"]["id"] == "ideal_morning"
    assert game["scenario"]["start_time"] == "2026-06-01T05:30:00+00:00"
    assert game["economy"]["starting_capital"] == 25_000_000
    facilities = {row["facility_type"]: row["units"] for row in game["facilities"]}
    assert facilities == {
        "check_in_counter": 3,
        "security_lane": 1,
        "gate": 5,
        "waiting_area": 2,
    }

    started = client.post(
        f"/api/games/{game['game_id']}/simulate", json={"action": "start"}
    )
    assert started.status_code == 200
    metrics = started.json()["metrics"]
    assert metrics is not None
    assert metrics["flights"]["scheduled_flights"] == 8
    destinations = {row["destination"] for row in metrics["flights"]["flight_rows"]}
    assert destinations == {"BLR", "ATQ", "NAG", "TIR", "LHR", "CDG", "FRA", "BCN"}
    assert metrics["flow"]["passengers"]["admitted_to_processing"] > 0


def test_ideal_route_serves_the_spa_entry(client, monkeypatch, tmp_path):
    index = tmp_path / "index.html"
    index.write_text("<html><body>ideal</body></html>", encoding="utf-8")
    monkeypatch.setattr(api_app, "FRONTEND_DIST", tmp_path)

    response = client.get("/ideal")
    assert response.status_code == 200
    assert "ideal" in response.text


def test_ideal_route_is_clear_when_no_build_exists(client, monkeypatch, tmp_path):
    monkeypatch.setattr(api_app, "FRONTEND_DIST", tmp_path / "missing")
    assert client.get("/ideal").status_code == 404
