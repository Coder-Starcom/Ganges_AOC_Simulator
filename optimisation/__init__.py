"""Budget-constrained infrastructure optimisation over the verified simulator.

The package is independent of the API and frontend. It reads the M3 facility
catalogue and evaluates candidate infrastructure plans with the real M4/M5
runners; it never mutates the caller's active infrastructure state.
"""

from optimisation.evaluation import ObjectiveConfig, PlanEvaluation, evaluate_plan
from optimisation.plans import Plan, RealisedPlan, realise_plan
from optimisation.solver import (
    OptimisationConfig,
    OptimisationResult,
    greedy_bottleneck_plan,
    run_optimiser,
)

__all__ = [
    "ObjectiveConfig",
    "OptimisationConfig",
    "OptimisationResult",
    "Plan",
    "PlanEvaluation",
    "RealisedPlan",
    "evaluate_plan",
    "greedy_bottleneck_plan",
    "realise_plan",
    "run_optimiser",
]
