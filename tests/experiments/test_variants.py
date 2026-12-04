from __future__ import annotations

from simulation.scenario import Scenario

from experiments.config import DemandCondition, ServiceCondition
from experiments.variants import build_scenario


def test_variant_changes_only_declared_factors():
    base = Scenario.load("data/scenarios/flight_bottleneck.json")
    demand = DemandCondition(id="peak", demand_intensity=2.6, label="Peak")
    service = ServiceCondition(id="volatile", check_in_cv=0.65, security_cv=0.55, label="V")

    variant = build_scenario(base, demand, service)

    assert variant.demand_intensity == 2.6
    check_in = variant.flow.service_times[next(iter(variant.flow.service_times))]
    assert check_in.coefficient_of_variation in (0.65, 0.55)
    assert variant.flow.arrivals == base.flow.arrivals
    assert variant.flights == base.flights
    assert variant.routes == base.routes
    assert variant.random_seed == base.random_seed
    assert variant.infrastructure == base.infrastructure
    assert base.demand_intensity == 1.8


def test_variant_updates_the_matching_stage_variability():
    base = Scenario.load("data/scenarios/flight_bottleneck.json")
    demand = DemandCondition(id="base", demand_intensity=1.8, label="Base")
    service = ServiceCondition(id="volatile", check_in_cv=0.65, security_cv=0.55, label="V")

    variant = build_scenario(base, demand, service)

    by_name = {
        facility_type.value: config
        for facility_type, config in variant.flow.service_times.items()
    }
    assert by_name["check_in_counter"].coefficient_of_variation == 0.65
    assert by_name["security_lane"].coefficient_of_variation == 0.55


def test_variant_preserves_validated_scenario_invariants():
    base = Scenario.load("data/scenarios/flight_bottleneck.json")
    variant = build_scenario(
        base,
        DemandCondition(id="low", demand_intensity=0.8, label="Low"),
        ServiceCondition(id="baseline", check_in_cv=0.35, security_cv=0.3, label="B"),
    )
    # Re-serialising and reloading is a full schema validation pass.
    assert Scenario.from_dict(variant.to_dict()).to_dict() == variant.to_dict()
