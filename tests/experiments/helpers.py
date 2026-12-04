"""Shared builders for experiment tests (not a test module)."""

from __future__ import annotations

from experiments.config import (
    BudgetCondition,
    DemandCondition,
    ExperimentConfig,
    ServiceCondition,
)


def make_config(**overrides) -> ExperimentConfig:
    defaults = dict(
        experiment_id="unit_test",
        version=1,
        description="unit test configuration",
        base_scenario="data/scenarios/flight_bottleneck.json",
        demand_conditions=(DemandCondition(id="base", demand_intensity=1.8, label="Base"),),
        budget_conditions=(BudgetCondition(id="standard", amount=20_000_000.0),),
        service_conditions=(
            ServiceCondition(
                id="baseline", check_in_cv=0.35, security_cv=0.3, label="Baseline"
            ),
        ),
        policies=("no_investment", "greedy_bottleneck", "optimiser"),
        seeds=(101, 102),
        optimiser={"beam_width": 1, "max_depth": 1, "search_seeds": [201]},
        objective={"waiting_time_value_inr_per_minute": 25.0},
    )
    defaults.update(overrides)
    return ExperimentConfig(**defaults)
