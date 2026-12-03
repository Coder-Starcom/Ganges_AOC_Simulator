import json
from pathlib import Path

from scripts.run_flow import main

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCENARIO_DIR = PROJECT_ROOT / "data" / "scenarios"
CONSTRAINED = SCENARIO_DIR / "flow_constrained.json"


def test_cli_writes_flow_outputs(tmp_path, capsys):
    assert main(["--scenario", str(CONSTRAINED), "--output-dir", str(tmp_path)]) == 0
    output = capsys.readouterr().out
    assert "Scenario: flow_constrained | seed=202" in output
    assert "Passenger stages:" in output
    assert "Flow fingerprint:" in output

    run_dir = tmp_path / "flow_constrained_seed202"
    for name in ["flow_summary.json", "flow_passengers.csv", "flow_config.json"]:
        assert (run_dir / name).is_file(), name

    summary = json.loads((run_dir / "flow_summary.json").read_text(encoding="utf-8"))
    assert (
        summary["passengers"]["completed_processing_at_horizon"]
        + summary["passengers"]["unresolved_at_horizon"]
        == summary["admitted_to_processing"]
    )
    assert summary["waiting_area"]["capacity_violations"] == 0
    config = json.loads((run_dir / "flow_config.json").read_text(encoding="utf-8"))
    assert config["resolved_seed"] == 202
    assert config["flow_fingerprint"] == summary["flow_fingerprint"]


def test_cli_same_seed_is_reproducible(tmp_path, capsys):
    assert main(["--scenario", str(CONSTRAINED), "--output-dir", str(tmp_path / "a")]) == 0
    capsys.readouterr()
    assert main(["--scenario", str(CONSTRAINED), "--output-dir", str(tmp_path / "b")]) == 0
    capsys.readouterr()
    summary_a = json.loads(
        (tmp_path / "a" / "flow_constrained_seed202" / "flow_summary.json").read_text(
            encoding="utf-8"
        )
    )
    summary_b = json.loads(
        (tmp_path / "b" / "flow_constrained_seed202" / "flow_summary.json").read_text(
            encoding="utf-8"
        )
    )
    assert summary_a == summary_b


def test_cli_json_output_is_machine_readable(tmp_path, capsys):
    assert main(["--scenario", str(CONSTRAINED), "--output-dir", str(tmp_path), "--json"]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["scenario_id"] == "flow_constrained"
    assert summary["flow_config"]["check_in_probability"] == 1.0
    assert summary["costs"]["capital_spent"] == 0


def test_cli_rejects_scenario_without_flow(tmp_path, capsys):
    data = json.loads(CONSTRAINED.read_text(encoding="utf-8"))
    data.pop("flow")
    path = tmp_path / "no_flow.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    assert main(["--scenario", str(path), "--output-dir", str(tmp_path / "runs")]) == 2
    assert "has no flow configuration" in capsys.readouterr().err


def test_cli_rejects_missing_processing_capacity(tmp_path, capsys):
    data = json.loads(CONSTRAINED.read_text(encoding="utf-8"))
    data["infrastructure"]["initial_facilities"] = [
        {"facility_type": "security_lane", "units": 1},
        {"facility_type": "gate", "units": 1},
        {"facility_type": "waiting_area", "units": 1},
    ]
    path = tmp_path / "no_counters.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    assert main(["--scenario", str(path), "--output-dir", str(tmp_path / "runs")]) == 2
    assert "no operational check-in counter" in capsys.readouterr().err
