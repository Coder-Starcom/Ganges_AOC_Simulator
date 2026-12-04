"""Human-readable and JSON reporting for optimisation results."""

from __future__ import annotations

import json
from pathlib import Path

from optimisation.evaluation import PlanEvaluation
from optimisation.solver import OptimisationResult

CURRENCY = "INR"


def _money(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value:,.0f}"


def _number(value: float | None, digits: int = 2) -> str:
    if value is None:
        return "n/a"
    return f"{value:,.{digits}f}"


def _facility_counts(state: dict) -> dict[str, int]:
    counts: dict[str, int] = {}
    for facility in state["facilities"]:
        counts[facility["facility_type"]] = counts.get(facility["facility_type"], 0) + 1
    return counts


def format_actions(evaluation: PlanEvaluation) -> list[str]:
    plan = evaluation.plan
    lines: list[str] = []
    for facility_type, count in plan.to_dict()["construct"].items():
        lines.append(f"construct {count} x {facility_type}")
    for facility_type, count in plan.to_dict()["upgrade"].items():
        lines.append(f"upgrade {count} x {facility_type}")
    if not lines:
        lines.append("no action (keep current infrastructure)")
    return lines


def _comparison_rows(result: OptimisationResult) -> list[tuple[str, PlanEvaluation]]:
    return [
        ("no investment", result.no_investment),
        ("greedy bottleneck", result.greedy_bottleneck),
        ("optimiser", result.recommended),
    ]


def format_text(result: OptimisationResult) -> str:
    recommended = result.recommended
    metrics = recommended.mean_metrics or {}
    realised = recommended.realised
    lines: list[str] = []
    lines.append(f"Scenario: {result.scenario_id}")
    lines.append(
        f"Search seeds: {', '.join(str(seed) for seed in result.search_seeds)} | "
        f"validation seeds: {', '.join(str(seed) for seed in result.evaluation_seeds)}"
    )
    lines.append(f"Starting budget: {_money(result.starting_budget)} {CURRENCY}")
    counts = _facility_counts(result.initial_state)
    lines.append(
        "Initial facilities: "
        + ", ".join(f"{name}={count}" for name, count in sorted(counts.items()))
    )
    lines.append("")
    lines.append("Recommended plan")
    for line in format_actions(recommended):
        lines.append(f"  - {line}")
    final_counts = (
        _facility_counts(realised.state.to_dict()) if realised.state is not None else {}
    )
    lines.append(
        "Final facilities: "
        + ", ".join(f"{name}={count}" for name, count in sorted(final_counts.items()))
    )
    lines.append(
        f"Capital cost: {_money(realised.capex)} {CURRENCY} | "
        f"budget after: {_money(realised.available_budget_after)} {CURRENCY} | "
        f"within budget: {realised.within_budget}"
    )
    lines.append(
        f"Operating cost/hour: {_money(realised.operating_cost_per_hour)} {CURRENCY}"
    )
    lines.append("")
    lines.append(
        f"Objective: {_number(recommended.objective)} {CURRENCY} "
        "(mean over validation seeds)"
    )
    lines.append(f"  waiting-time cost: {_money(metrics.get('waiting_time_cost'))} {CURRENCY}")
    lines.append(
        f"  operating cost over horizon: {_money(metrics.get('operating_cost_over_horizon'))} {CURRENCY}"
    )
    lines.append(f"  capital charge: {_money(metrics.get('capital_charge'))} {CURRENCY}")
    lines.append(
        f"  unresolved-passenger penalty: {_money(metrics.get('unresolved_passenger_penalty'))} {CURRENCY}"
    )
    lines.append(
        f"  no-gate-passenger penalty: {_money(metrics.get('no_gate_passenger_penalty'))} {CURRENCY}"
    )
    lines.append(
        f"Passenger metrics: mean wait {_number(metrics.get('mean_wait_minutes'))} min, "
        f"p95 {_number(metrics.get('p95_wait_minutes'))} min, "
        f"unresolved {_number(metrics.get('unresolved_at_horizon'), 0)}, "
        f"boarded {_number(metrics.get('boarded'), 0)}, "
        f"completion {_number((metrics.get('completion_rate') or 0) * 100, 1)}%"
    )
    spread = recommended.objective_spread
    if spread:
        lines.append(
            f"Objective variability: min {_number(spread['min'])}, "
            f"max {_number(spread['max'])}, sd {_number(spread['std_dev'])} "
            f"across {spread['count']} seeds"
        )
    lines.append("")
    lines.append("Comparison with baselines (same validation seeds)")
    header = (
        "policy            objective      capex    mean wait   p95    unresolved  boarded  no gate"
    )
    lines.append(header)
    for label, evaluation in _comparison_rows(result):
        m = evaluation.mean_metrics or {}
        lines.append(
            f"{label:<16} {_number(evaluation.objective, 0):>12} "
            f"{_money(evaluation.realised.capex):>10} "
            f"{_number(m.get('mean_wait_minutes')):>11} "
            f"{_number(m.get('p95_wait_minutes')):>7} "
            f"{_number(m.get('unresolved_at_horizon'), 0):>10} "
            f"{_number(m.get('boarded'), 0):>8} "
            f"{_number(m.get('no_gate_passengers'), 0):>8}"
        )
    lines.append("")
    solver = result.solver
    lines.append(
        f"Solver: {solver['method']} | beam width {solver['beam_width']} | "
        f"depth {solver['max_depth']} | {solver['evaluated_plans']} plan evaluations"
    )
    lines.append(
        f"Runtime: {solver['runtime_seconds']} s | global optimality claimed: "
        f"{solver['global_optimality_claimed']}"
    )
    lines.append(
        "All monetary values are synthetic modelling assumptions, not observations "
        "from a real airport."
    )
    return "\n".join(lines)


def write_json(result: OptimisationResult, path: str | Path | None = None) -> Path | None:
    payload = json.dumps(result.to_dict(), indent=2, sort_keys=True) + "\n"
    if path is None:
        return None
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(payload, encoding="utf-8")
    return path
