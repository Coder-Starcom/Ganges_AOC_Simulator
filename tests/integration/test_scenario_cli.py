import json
from pathlib import Path

from scripts.run_scenario import main

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCENARIO_DIR = PROJECT_ROOT / "data" / "scenarios"


def test_cli_runs_low_normal_and_peak_scenarios(tmp_path):
    totals = {}
    for name in ["low_demand", "normal_demand", "peak_demand"]:
        exit_code = main(
            [
                "--scenario",
                str(SCENARIO_DIR / f"{name}.json"),
                "--output-dir",
                str(tmp_path),
            ]
        )
        assert exit_code == 0
        scenario = json.loads(
            (SCENARIO_DIR / f"{name}.json").read_text(encoding="utf-8")
        )
        run_dir = tmp_path / f"{name}_seed{scenario['random_seed']}"
        summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
        totals[name] = summary["total_passengers"]
        assert (run_dir / "passengers.csv").is_file()
        assert summary["total_passengers"] == (
            summary["total_served_with_itinerary"] + summary["total_unserved"]
        )

    assert totals["low_demand"] < totals["normal_demand"] < totals["peak_demand"]


def test_cli_rejects_invalid_scenario(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text('{"scenario_id": "bad"}', encoding="utf-8")
    assert main(["--scenario", str(bad), "--output-dir", str(tmp_path / "runs")]) == 2
