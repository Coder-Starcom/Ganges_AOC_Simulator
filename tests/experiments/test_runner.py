from __future__ import annotations

import json

import pytest

from experiments.aggregate import load_and_write_summary
from experiments.plots import generate_all_plots
from experiments.runner import ExperimentRunner, read_raw_records

from helpers import make_config


def small_config():
    return make_config(policies=("no_investment",), seeds=(101, 102))


def test_runner_records_real_engine_results_and_resumes(tmp_path):
    config = small_config()
    runner = ExperimentRunner(config, output_dir=tmp_path)
    result = runner.run()

    assert result["expected_runs"] == 2
    assert result["completed"] == 2
    assert result["failed"] == 0
    assert result["already_complete"] is False

    records = read_raw_records(tmp_path / "raw" / "runs.jsonl")
    assert len(records) == 2
    for record in records:
        assert record["status"] == "ok"
        assert record["plan"] == {"construct": {}, "upgrade": {}}
        metrics = record["metrics"]
        assert metrics["capital_expenditure"] == 0
        assert metrics["flow_fingerprint"]
        assert metrics["boarding_fingerprint"]
        assert metrics["objective"] > 0

    manifest = json.loads((tmp_path / "run_manifest.json").read_text(encoding="utf-8"))
    assert manifest["config_hash"] == config.config_hash
    assert manifest["environment"]["python"]

    # Resuming must not duplicate successful runs.
    again = ExperimentRunner(config, output_dir=tmp_path).run()
    assert again["already_complete"] is True
    assert len(read_raw_records(tmp_path / "raw" / "runs.jsonl")) == 2


def test_runner_refuses_records_from_a_different_config(tmp_path):
    config = small_config()
    ExperimentRunner(config, output_dir=tmp_path).run()

    changed = make_config(
        policies=("no_investment",),
        seeds=(101, 102),
        version=2,
    )
    from experiments.runner import ExperimentRunError

    with pytest.raises(ExperimentRunError, match="different config hash"):
        ExperimentRunner(changed, output_dir=tmp_path).run()


def test_summary_and_plots_are_built_from_saved_records(tmp_path):
    config = small_config()
    ExperimentRunner(config, output_dir=tmp_path).run()
    summary = load_and_write_summary(config, tmp_path)

    assert summary["successful_runs"] == 2
    assert summary["missing_runs"] == []

    records = read_raw_records(tmp_path / "raw" / "runs.jsonl")
    written = generate_all_plots(config, summary, records, tmp_path)
    names = {path.name for path in written}
    assert {
        "waiting_time.png",
        "operating_cost.png",
        "throughput.png",
        "objective_vs_demand.png",
        "capex_vs_performance.png",
        "objective_by_seed.png",
    } <= names
    assert (tmp_path / "plots" / "waiting_time.png").stat().st_size > 0
    assert (tmp_path / "plots" / "index.csv").is_file()
