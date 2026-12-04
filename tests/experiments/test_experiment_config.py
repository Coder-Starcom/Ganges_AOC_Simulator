from __future__ import annotations

import json

import pytest

from experiments.config import (
    BudgetCondition,
    DemandCondition,
    ExperimentConfig,
    ExperimentConfigError,
    ServiceCondition,
)

from helpers import make_config


def test_shipped_configs_load_and_are_disjoint_in_seeds():
    for name in ("main_grid", "service_variability"):
        config = ExperimentConfig.load(f"data/experiments/{name}.json")
        assert config.experiment_id == name
        assert set(config.planning_seeds).isdisjoint(config.seeds)
        assert len(config.expected_run_keys()) == (
            len(config.condition_combinations())
            * len(config.policies)
            * len(config.seeds)
        )


def test_planning_seeds_must_be_disjoint_from_evaluation_seeds():
    with pytest.raises(ExperimentConfigError, match="disjoint"):
        make_config(optimiser={"search_seeds": [101]})


def test_planning_seeds_are_required():
    with pytest.raises(ExperimentConfigError, match="search_seeds is required"):
        make_config(optimiser={})


def test_unknown_keys_are_rejected():
    with pytest.raises(ExperimentConfigError, match="unknown optimiser keys"):
        make_config(optimiser={"search_seeds": [201], "surrogate": True})
    with pytest.raises(ExperimentConfigError, match="unknown objective keys"):
        make_config(objective={"revenue_weight": 1.0})


def test_duplicate_conditions_and_seeds_are_rejected():
    with pytest.raises(ExperimentConfigError, match="duplicate demand"):
        make_config(
            demand_conditions=(
                DemandCondition(id="base", demand_intensity=1.8, label="A"),
                DemandCondition(id="base", demand_intensity=2.0, label="B"),
            )
        )
    with pytest.raises(ExperimentConfigError, match="duplicate seeds"):
        make_config(seeds=(101, 101))


def test_two_seeds_are_required_for_variability():
    with pytest.raises(ExperimentConfigError, match="at least two independent seeds"):
        make_config(seeds=(101,))


def test_condition_validation():
    with pytest.raises(ExperimentConfigError):
        DemandCondition(id="Bad Id", demand_intensity=1.0, label="x")
    with pytest.raises(ExperimentConfigError):
        DemandCondition(id="ok", demand_intensity=0.0, label="x")
    with pytest.raises(ExperimentConfigError):
        BudgetCondition(id="ok", amount=-1.0)
    with pytest.raises(ExperimentConfigError):
        ServiceCondition(id="ok", check_in_cv=0.0, security_cv=0.3, label="x")


def test_round_trip_and_hash_are_stable():
    config = make_config()
    payload = json.loads(json.dumps(config.to_dict()))
    restored = ExperimentConfig.from_dict(payload)
    assert restored == config
    assert restored.config_hash == config.config_hash
    assert restored.planning_seeds == (201,)


def test_missing_toplevel_key_is_rejected():
    payload = make_config().to_dict()
    del payload["objective"]
    with pytest.raises(ExperimentConfigError, match="missing config keys"):
        ExperimentConfig.from_dict(payload)
