import csv
import json

from simulation.runner import run_and_write


def test_runner_writes_all_structured_outputs(tmp_path, normal_scenario, network):
    run, run_dir = run_and_write(
        normal_scenario,
        network=network,
        seed_override=4242,
        output_dir=tmp_path,
    )
    assert run_dir.name == "normal_demand_seed4242"
    for name in [
        "passengers.csv",
        "summary.json",
        "run_config.json",
        "demand_by_route.csv",
        "demand_by_category.csv",
        "demand_by_interval.csv",
        "demand_by_travel_date.csv",
        "willingness_to_pay_by_category.csv",
    ]:
        assert (run_dir / name).is_file(), name

    with (run_dir / "passengers.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == run.summary["total_passengers"]
    assert rows[0]["scenario_id"] == "normal_demand"
    assert rows[0]["seed"] == "4242"

    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    assert summary["passenger_fingerprint"] == run.summary["passenger_fingerprint"]
    config = json.loads((run_dir / "run_config.json").read_text(encoding="utf-8"))
    assert config["resolved_seed"] == 4242
    assert config["passenger_fingerprint"] == summary["passenger_fingerprint"]
    assert len(config["routes"]) == 20
