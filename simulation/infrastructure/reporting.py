"""Deterministic human-readable infrastructure reporting.

All numbers come from the live infrastructure state and catalogue. Nothing in
this module is hard-coded example output.
"""

from __future__ import annotations

import math

from simulation.infrastructure.facilities import FacilityCatalog, FacilityType
from simulation.infrastructure.state import (
    ActionReceipt,
    ActionType,
    InfrastructureState,
)


def format_money(amount: float, currency: str = "INR") -> str:
    if not math.isfinite(amount):
        raise ValueError("amount must be finite")
    if math.isclose(amount, round(amount), abs_tol=1e-9):
        rendered = f"{amount:,.0f}"
    else:
        rendered = f"{amount:,.2f}"
    return f"{currency} {rendered}"


def inventory_rows(
    state: InfrastructureState, catalog: FacilityCatalog
) -> list[dict[str, object]]:
    """Grouped inventory in deterministic facility-type order."""
    rows: list[dict[str, object]] = []
    for facility_type in FacilityType:
        facilities = state.facilities_of_type(facility_type)
        if not facilities:
            continue
        spec = catalog.spec(facility_type)
        rows.append(
            {
                "facility_type": facility_type.value,
                "display_name": spec.display_name,
                "units": len(facilities),
                "capacity_kind": spec.capacity_kind.value,
                "capacity": state.capacity(facility_type),
                "capacity_unit": spec.capacity_unit,
                "operating_cost_per_hour": sum(
                    float(facility.operating_cost_per_hour) for facility in facilities
                ),
            }
        )
    return rows


def inventory_lines(state: InfrastructureState, catalog: FacilityCatalog) -> list[str]:
    rows = inventory_rows(state, catalog)
    if not rows:
        return ["  (no facilities)"]
    lines = []
    for row in rows:
        lines.append(
            f"  {row['facility_type']:<18} {row['units']:>2} unit(s)   "
            f"capacity={row['capacity']} {row['capacity_unit']}"
        )
    return lines


def economy_lines(
    state: InfrastructureState, catalog: FacilityCatalog, period_hours: int
) -> list[str]:
    economy = state.economy
    if isinstance(period_hours, bool) or not isinstance(period_hours, int) or period_hours <= 0:
        raise ValueError("period_hours must be a positive integer")
    period_minutes = period_hours * 60
    period_cost = state.operating_cost_for_minutes(period_minutes)
    return [
        f"  starting budget:  {format_money(economy.starting_capital, economy.currency)}",
        f"  capital spent:    {format_money(economy.capital_spent, economy.currency)}",
        f"  operating cost:   {format_money(economy.operating_cost_accrued, economy.currency)}"
        f" (accrued over {economy.operating_minutes} min)",
        f"  available budget: {format_money(economy.available_budget, economy.currency)}",
        f"  operating rate:   {format_money(state.operating_cost_per_hour, economy.currency)} per hour",
        f"  estimate for {period_hours}h: "
        f"{format_money(period_cost, economy.currency)}",
    ]


def action_lines(
    receipt: ActionReceipt, catalog: FacilityCatalog
) -> list[str]:
    action = receipt.action
    if action.action_type is ActionType.CONSTRUCT:
        assert action.facility_type is not None
        spec = catalog.spec(action.facility_type)
        headline = f"Construct {action.units} x {spec.display_name}"
    else:
        facility_id = action.facility_id or ""
        facility_type = receipt.state.facility(facility_id).facility_type
        headline = f"Upgrade {catalog.spec(facility_type).display_name} {facility_id}"
    currency = receipt.state.economy.currency
    return [
        headline,
        f"  affected facilities: {', '.join(receipt.affected_facility_ids)}",
        f"  capital cost:        {format_money(receipt.capex, currency)}",
        f"  available budget:    {format_money(receipt.available_budget_after, currency)}",
        f"  operating rate:      "
        f"{format_money(receipt.operating_cost_per_hour_after, currency)} per hour",
    ]


def snapshot_lines(
    state: InfrastructureState, catalog: FacilityCatalog, period_hours: int
) -> list[str]:
    """Inventory + capability + economy for one state."""
    capacity_kinds = ", ".join(
        f"{facility_type.value}={state.capacity(facility_type)} "
        f"{catalog.spec(facility_type).capacity_unit}"
        for facility_type in FacilityType
    )
    return [
        f"Airport: {state.airport.code} - {state.airport.name}",
        "Facilities:",
        *inventory_lines(state, catalog),
        "Operational capacity:",
        f"  {capacity_kinds}",
        "Economy:",
        *economy_lines(state, catalog, period_hours),
    ]
