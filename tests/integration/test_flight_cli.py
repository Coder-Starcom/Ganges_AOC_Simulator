import json
from pathlib import Path

from scripts.run_flights import main

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCENARIO_DIR = PROJECT_ROOT / "data" / "scenarios"
NORMAL = SCENARIO_DIR / "flight_normal.json"


def test_cli_writes_flight_outputs(tmp_path, capsys):
    assert main(["--scenario", str(NORMAL), "--output-dir", str(tmp_path)]) == 0
    output = capsys.readouterr().out
    assert "Scenario: flight_normal | seed=202" in output
    assert "Gate allocation:" in output
    assert "Passenger outcomes:" in output
    assert "Boarding fingerprint:" in output

    run_dir = tmp_path / "flight_normal_seed202"
    for name in [
        "flight_summary.json",
        "flight_passengers.csv",
        "flights.csv",
        "gate_allocations.csv",
        "flight_config.json",
    ]:
        assert (run_dir / name).is_file(), name

    summary = json.loads((run_dir / "flight_summary.json").read_text(encoding="utf-8"))
    assert summary["gates"]["conflict_count"] == 0
    assert summary["flights"]["total"] == 13
    config = json.loads((run_dir / "flight_config.json").read_text(encoding="utf-8"))
    assert config["resolved_seed"] == 202
    assert config["boarding_fingerprint"] == summary["boarding_fingerprint"]


def test_cli_same_seed_is_reproducible(tmp_path, capsys):
    assert main(["--scenario", str(NORMAL), "--output-dir", str(tmp_path / "a")]) == 0
    first = json.loads(
        (tmp_path / "a" / "flight_normal_seed202" / "flight_summary.json").read_text(
            encoding="utf-8"
        )
    )
    capsys.readouterr()
    assert main(["--scenario", str(NORMAL), "--output-dir", str(tmp_path / "b")]) == 0
    second = json.loads(
        (tmp_path / "b" / "flight_normal_seed202" / "flight_summary.json").read_text(
            encoding="utf-8"
        )
    )
    assert first == second


def test_cli_json_output(tmp_path, capsys):
    assert main(["--scenario", str(NORMAL), "--output-dir", str(tmp_path), "--json"]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["scenario_id"] == "flight_normal"
    assert summary["flights"]["boarded"] == summary["passengers"]["boarded"]


def test_cli_rejects_scenario_without_flights(tmp_path, capsys):
    data = json.loads(NORMAL.read_text(encoding="utf-8"))
    data.pop("flights")
    path = tmp_path / "no_flights.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    assert main(["--scenario", str(path), "--output-dir", str(tmp_path / "runs")]) == 2
    assert "has no flights configuration" in capsys.readouterr().err


def test_cli_rejects_schedule_outside_window(tmp_path, capsys):
    data = json.loads(NORMAL.read_text(encoding="utf-8"))
    data["flights"]["flights"][0]["scheduled_departure"] = "2026-06-01T09:00:00+00:00"
    path = tmp_path / "late_flight.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    assert main(["--scenario", str(path), "--output-dir", str(tmp_path / "runs")]) == 2
    assert "after the simulation window" in capsys.readouterr().err
