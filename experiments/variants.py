"""Build scenario variants for an experiment cell.

Only the factors named by the experiment are changed. Route rates, category mix,
arrival offsets, schedule and facility catalogue are held at their base values.
"""

from __future__ import annotations

from dataclasses import replace

from simulation.operations.flow_config import ServiceTimeConfig, ServiceDistribution
from simulation.scenario import Scenario

from experiments.config import BudgetCondition, DemandCondition, ServiceCondition


def build_scenario(
    base_scenario: Scenario,
    demand: DemandCondition,
    service: ServiceCondition,
) -> Scenario:
    """Return a validated scenario with the experiment's demand/service overrides."""
    if base_scenario.flow is None:
        raise ValueError("base scenario has no flow configuration; cannot override service")
    flow = base_scenario.flow
    service_times = dict(flow.service_times)
    for facility_type in service_times:
        name = facility_type.value
        if name == "check_in_counter":
            cv = service.check_in_cv
        elif name == "security_lane":
            cv = service.security_cv
        else:
            continue
        service_times[facility_type] = ServiceTimeConfig(
            distribution=ServiceDistribution.LOGNORMAL,
            coefficient_of_variation=float(cv),
        )
    return replace(
        base_scenario,
        demand_intensity=float(demand.demand_intensity),
        flow=replace(flow, service_times=service_times),
    )


def budget_amount(budget: BudgetCondition) -> float:
    return float(budget.amount)
