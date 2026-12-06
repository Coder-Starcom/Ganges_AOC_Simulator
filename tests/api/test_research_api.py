"""API contract tests for the additive research endpoints."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from api.app import app


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


@pytest.fixture(scope="module")
def completed_run(client):
    response = client.post(
        "/api/research/runs",
        json={"scenario_id": "ideal_morning", "label": "API test run"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_scenarios_are_listed_and_detailed(client):
    listing = client.get("/api/research/scenarios")
    assert listing.status_code == 200
    ids = {row["scenario_id"] for row in listing.json()}
    assert "ideal_morning" in ids
    assert "demand_only" not in ids

    detail = client.get("/api/research/scenarios/ideal_morning")
    assert detail.status_code == 200
    payload = detail.json()
    assert payload["playable"] is True
    assert payload["facility_units"]["security_lane"] >= 1
    assert payload["overrides_supported"]["facility_units"] is True
    assert "facility_catalog" in payload


def test_unknown_scenario_and_run_return_404(client):
    assert client.get("/api/research/scenarios/nope").status_code == 404
    assert client.get("/api/research/runs/run_nope").status_code == 404
    assert client.get("/api/research/experiments/nope").status_code == 404


def test_invalid_run_configuration_is_rejected(client):
    response = client.post(
        "/api/research/runs",
        json={"scenario_id": "ideal_morning", "demand_intensity": 0},
    )
    assert response.status_code == 422

    response = client.post(
        "/api/research/runs",
        json={"scenario_id": "ideal_morning", "facility_units": {"runway": 1}},
    )
    assert response.status_code == 400
    assert "unknown facility type" in response.json()["detail"]


def test_completed_run_matches_engine_and_is_persisted(client, completed_run):
    assert completed_run["status"] == "completed"
    assert completed_run["kpis"]["admitted"] == 948
    assert completed_run["kpis"]["boarded"] == 161
    assert completed_run["meta"]["passenger_count"] == 948

    listed = client.get("/api/research/runs")
    assert listed.status_code == 200
    assert completed_run["id"] in {row["id"] for row in listed.json()}

    stored = client.get(f"/api/research/runs/{completed_run['id']}")
    assert stored.status_code == 200
    assert stored.json()["kpis"] == completed_run["kpis"]


def test_twin_payload_is_complete_and_consistent(client, completed_run):
    response = client.get(f"/api/research/runs/{completed_run['id']}/twin")
    assert response.status_code == 200
    twin = response.json()
    assert twin["presentation"]["engine_is_source_of_truth"] is True
    assert len(twin["agents"]) == twin["meta"]["passenger_count"]
    assert sum(agent["count"] for agent in twin["agents"]) == 948
    assert twin["series"]["series"]["arrived_cumulative"][-1] == 948
    assert len(twin["aircraft"]) == twin["kpis"]["flights_operated"]
    assert twin["layout"]["gates"]
    assert all("points" in agent for agent in twin["agents"])
    assert twin["assumptions"]["not_modelled"]


def test_run_exports_match_the_selected_run(client, completed_run):
    csv_response = client.get(
        f"/api/research/runs/{completed_run['id']}/export?format=csv"
    )
    assert csv_response.status_code == 200
    assert csv_response.headers["content-type"].startswith("text/csv")
    lines = csv_response.text.strip().splitlines()
    assert lines[0].startswith("minute,arrived_cumulative")
    assert len(lines) > 100

    json_response = client.get(
        f"/api/research/runs/{completed_run['id']}/export?format=json"
    )
    assert json_response.status_code == 200
    assert json_response.json()["run"]["id"] == completed_run["id"]

    assert (
        client.get(
            f"/api/research/runs/{completed_run['id']}/export?format=xml"
        ).status_code
        == 422
    )


def test_committed_experiments_expose_real_results(client):
    response = client.get("/api/research/experiments")
    assert response.status_code == 200
    rows = {row["experiment_id"]: row for row in response.json()}
    assert rows["main_grid"]["status"] == "completed"
    assert rows["main_grid"]["recorded_runs"] == 90
    assert len(rows["main_grid"]["groups"]) == 18

    detail = client.get("/api/research/experiments/main_grid")
    assert detail.status_code == 200
    assert detail.json()["comparisons"]
    assert detail.json()["environment"]["python"]

    export = client.get("/api/research/experiments/main_grid/export?format=csv")
    assert export.status_code == 200
    assert "experiment_id,policy" in export.text.splitlines()[0]


def test_optimisation_job_lifecycle_and_materialisation(client):
    submitted = client.post(
        "/api/research/optimisations",
        json={
            "scenario_id": "flight_bottleneck",
            "budget_override": 20000000,
            "max_depth": 0,
            "beam_width": 1,
            "evaluation_seeds": [101],
        },
    )
    assert submitted.status_code == 202
    job = submitted.json()
    assert job["status"] in {"queued", "running"}
    assert job["progress"] is None

    deadline = time.time() + 90
    while time.time() < deadline:
        job = client.get(f"/api/research/optimisations/{job['id']}").json()
        if job["status"] in {"completed", "failed"}:
            break
        time.sleep(1)

    assert job["status"] == "completed", job.get("error")
    result = job["result"]
    assert result["constraints"]["global_optimality_claimed"] is False
    assert {row["id"] for row in result["comparison"]} == {
        "no_investment",
        "greedy_bottleneck",
        "optimiser",
    }
    assert result["solver"]["runtime_seconds"] >= 0

    materialised = client.post(
        f"/api/research/optimisations/{job['id']}/materialise"
    )
    assert materialised.status_code == 201
    assert materialised.json()["config"]["materialised_from_job"] == job["id"]
    assert materialised.json()["kpis"]["admitted"] > 0


def test_game_routes_are_removed(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/api/scenarios").status_code == 404
    assert client.post("/api/games", json={}).status_code in {404, 405}
    assert client.get("/ideal").status_code == 404
