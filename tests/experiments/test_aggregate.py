from __future__ import annotations

import json

from experiments.aggregate import aggregate_records, summarize, write_summary
from experiments.config import ExperimentConfig, run_key

from helpers import make_config


def record(config: ExperimentConfig, policy: str, seed: int, objective: float, wait: float) -> dict:
    demand = config.demand_conditions[0]
    budget = config.budget_conditions[0]
    service = config.service_conditions[0]
    return {
        "schema_version": 1,
        "run_key": run_key(config.experiment_id, demand.id, budget.id, service.id, policy, seed),
        "experiment_id": config.experiment_id,
        "config_hash": config.config_hash,
        "demand_condition": demand.to_dict(),
        "budget_condition": budget.to_dict(),
        "service_condition": service.to_dict(),
        "policy": policy,
        "seed": seed,
        "status": "ok",
        "error": None,
        "plan": {"construct": {}, "upgrade": {}},
        "plan_generation": {"source": "test"},
        "metrics": {"objective": objective, "mean_wait_minutes": wait, "boarded": 100},
        "evaluation_seconds": 0.1,
    }


def test_summarize_reports_sample_statistics_and_ci():
    stats = summarize([1.0, 2.0, 3.0])
    assert stats["n"] == 3
    assert stats["mean"] == 2.0
    assert stats["sd"] == 1.0
    # t(0.975, df=2) = 4.303; half width = 4.303 / sqrt(3)
    assert abs(stats["ci95_half_width"] - 2.484) < 0.01
    assert summarize([])["mean"] is None
    assert summarize([5.0])["sd"] is None


def test_aggregate_groups_by_policy_and_seed():
    config = make_config(policies=("no_investment", "optimiser"))
    records = [
        record(config, "no_investment", 101, 1000.0, 5.0),
        record(config, "no_investment", 102, 1200.0, 7.0),
        record(config, "optimiser", 101, 800.0, 1.0),
        record(config, "optimiser", 102, 900.0, 1.5),
    ]
    summary = aggregate_records(config, records)
    assert summary["expected_runs"] == 4
    assert summary["successful_runs"] == 4
    assert summary["failed_runs"] == 0
    assert summary["missing_runs"] == []

    by_policy = {row["policy"]: row for row in summary["groups"]}
    no_invest = by_policy["no_investment"]["metrics"]["objective"]
    assert no_invest["mean"] == 1100.0
    assert no_invest["sd"] == 141.421356
    assert no_invest["n"] == 2
    assert by_policy["optimiser"]["metrics"]["mean_wait_minutes"]["mean"] == 1.25


def test_paired_policy_differences_use_matching_seeds():
    config = make_config(policies=("no_investment", "optimiser"))
    records = [
        record(config, "no_investment", 101, 1000.0, 5.0),
        record(config, "no_investment", 102, 1200.0, 7.0),
        record(config, "optimiser", 101, 700.0, 1.0),
        record(config, "optimiser", 102, 900.0, 1.5),
    ]
    summary = aggregate_records(config, records)
    comparison = summary["comparisons"][0]
    assert comparison["first"] == "no_investment"
    assert comparison["second"] == "optimiser"
    assert comparison["seeds"] == [101, 102]
    assert comparison["mean_difference"] == 300.0
    assert comparison["ci95_low"] is not None
    assert comparison["excludes_zero"] is True


def test_aggregate_uses_the_latest_record_per_run_key():
    config = make_config(policies=("no_investment",))
    first = record(config, "no_investment", 101, 1000.0, 5.0)
    second = record(config, "no_investment", 101, 500.0, 2.0)
    summary = aggregate_records(config, [first, second])
    assert summary["successful_runs"] == 1
    assert summary["groups"][0]["metrics"]["objective"]["mean"] == 500.0


def test_aggregate_counts_failures_and_missing_runs():
    config = make_config(policies=("no_investment", "optimiser"), seeds=(101, 102))
    failed = record(config, "optimiser", 101, 0.0, 0.0)
    failed["status"] = "failed"
    failed["metrics"] = None
    failed["error"] = "boom"
    summary = aggregate_records(config, [record(config, "no_investment", 101, 10.0, 1.0), failed])
    assert summary["failed_runs"] == 1
    assert summary["successful_runs"] == 1
    assert len(summary["missing_runs"]) == 2
    assert summary["failed_run_keys"]


def test_records_from_a_different_config_are_invalid():
    config = make_config()
    other = make_config(version=2)
    bad = record(other, "no_investment", 101, 1.0, 1.0)
    summary = aggregate_records(config, [bad])
    assert summary["invalid_records"]
    assert summary["successful_runs"] == 0


def test_write_summary_writes_json_and_csv(tmp_path):
    config = make_config(policies=("no_investment",))
    records = [
        record(config, "no_investment", 101, 1000.0, 5.0),
        record(config, "no_investment", 102, 1200.0, 7.0),
    ]
    summary = write_summary(config, records, tmp_path)
    assert (tmp_path / "derived" / "summary.json").is_file()
    csv_text = (tmp_path / "derived" / "summary.csv").read_text(encoding="utf-8")
    assert "objective_mean" in csv_text
    assert "no_investment" in csv_text
    saved = json.loads((tmp_path / "derived" / "summary.json").read_text(encoding="utf-8"))
    assert saved["successful_runs"] == summary["successful_runs"] == 2
