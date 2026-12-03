import json
from pathlib import Path

from scripts.demo_infrastructure import main

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCENARIO_PATH = PROJECT_ROOT / "data" / "scenarios" / "normal_demand.json"


def test_demo_cli_prints_initial_state_action_and_updated_state(capsys):
    assert main([]) == 0
    output = capsys.readouterr().out

    assert "Airport: DEL - Indira Gandhi International Airport" in output
    assert "check_in_counter    3 unit(s)   capacity=135 passengers_per_hour" in output
    assert "security_lane       1 unit(s)   capacity=180 passengers_per_hour" in output
    assert "waiting_area        1 unit(s)   capacity=350 persons" in output
    assert "starting budget:  INR 25,000,000" in output
    assert "operating rate:   INR 16,400 per hour" in output
    assert "Construct 2 x Check-in counter" in output
    assert "affected facilities: CHK-04, CHK-05" in output
    assert "capital cost:        INR 500,000" in output
    assert "available budget:    INR 24,500,000" in output
    assert "capacity=225 passengers_per_hour" in output
    assert "operating rate:      INR 17,200 per hour" in output
    assert "estimate for 24h: INR 393,600" in output
    assert "estimate for 24h: INR 412,800" in output


def test_demo_cli_output_is_repeatable(capsys):
    assert main([]) == 0
    first = capsys.readouterr().out
    assert main([]) == 0
    second = capsys.readouterr().out
    assert first == second


def test_demo_cli_json_report_matches_implementation(capsys):
    assert main(["--json"]) == 0
    payload = json.loads(capsys.readouterr().out)

    assert payload["initial"]["airport"]["code"] == "DEL"
    assert payload["initial"]["capacity_by_type"]["check_in_counter"] == 135
    assert payload["initial"]["economy"]["starting_capital"] == 25_000_000
    assert payload["actions"][0]["capex"] == 500_000
    assert payload["actions"][0]["affected_facility_ids"] == ["CHK-04", "CHK-05"]
    assert payload["updated"]["capacity_by_type"]["check_in_counter"] == 225
    assert payload["updated"]["economy"]["capital_spent"] == 500_000
    assert payload["operating_cost_period_hours"] == 24
    assert payload["operating_cost_estimate"] == 412_800


def test_demo_cli_supports_upgrade_and_custom_period(capsys):
    assert main(["--construct", "security_lane:1", "--upgrade", "WAIT-01", "--period-hours", "12"]) == 0
    output = capsys.readouterr().out
    assert "Construct 1 x Security lane" in output
    assert "affected facilities: SEC-02" in output
    assert "Upgrade Post-security waiting area WAIT-01" in output
    assert "operating rate:      INR 17,600 per hour" in output
    assert "estimate for 12h: INR 211,200" in output


def test_demo_cli_rejects_facility_limit(capsys):
    assert main(["--construct", "gate:999"]) == 2
    captured = capsys.readouterr()
    assert "facility limit" in captured.err
    assert captured.out == ""


def test_demo_cli_rejects_budget_overrun(capsys):
    assert main(["--construct", "gate:4"]) == 2
    captured = capsys.readouterr()
    assert "insufficient budget" in captured.err


def test_demo_cli_rejects_unknown_facility_type(capsys):
    assert main(["--construct", "hangar:1"]) == 2
    assert "unknown facility type" in capsys.readouterr().err


def test_demo_cli_reports_scenario_without_infrastructure(tmp_path, capsys):
    data = json.loads(SCENARIO_PATH.read_text(encoding="utf-8"))
    data.pop("infrastructure")
    scenario_path = tmp_path / "demand_only.json"
    scenario_path.write_text(json.dumps(data), encoding="utf-8")

    assert main(["--scenario", str(scenario_path)]) == 2
    assert "has no infrastructure configuration" in capsys.readouterr().err
