from dataclasses import replace
from datetime import timedelta

import pytest

from simulation.infrastructure.manager import AirportInfrastructure
from simulation.operations.arrivals import AirportArrival
from simulation.operations.flow import (
    AirportFlowSimulator,
    ProcessingState,
    flow_fingerprint,
)
from simulation.operations.flow_config import FlowError
from tests.operations.flow_helpers import (
    START,
    make_arrivals,
    make_flow_config,
    make_infrastructure,
    make_passenger,
    make_simulator,
)

CHECK_IN_SERVICE_MINUTES = 60.0 / 45.0
SECURITY_SERVICE_MINUTES = 60.0 / 180.0


def test_single_passenger_full_journey():
    sim = make_simulator(arrivals=make_arrivals(1))
    result = sim.run()
    passenger = result.passengers[0]

    assert passenger.state is ProcessingState.WAITING_AREA
    assert passenger.requires_check_in is True
    assert passenger.check_in_wait_minutes == pytest.approx(0.0, abs=1e-9)
    assert passenger.check_in_service_minutes == pytest.approx(CHECK_IN_SERVICE_MINUTES)
    assert passenger.security_wait_minutes == pytest.approx(0.0, abs=1e-9)
    assert passenger.security_service_minutes == pytest.approx(SECURITY_SERVICE_MINUTES)
    assert passenger.total_processing_minutes == pytest.approx(
        CHECK_IN_SERVICE_MINUTES + SECURITY_SERVICE_MINUTES, abs=1e-3
    )
    assert result.summary["passengers"]["completed_check_in"] == 1
    assert result.summary["passengers"]["completed_security"] == 1
    assert result.summary["passengers"]["in_waiting_area_at_horizon"] == 1
    assert result.summary["waiting_area"]["blocking_events"] == 0


def test_fifo_queue_order_and_deterministic_tie_break():
    sim = make_simulator(arrivals=make_arrivals(3, spacing_seconds=0))
    result = sim.run()
    ordered = sorted(result.passengers, key=lambda p: p.check_in_service_started)
    assert [p.passenger_id for p in ordered] == ["PAX-000000", "PAX-000001", "PAX-000002"]
    assert ordered[0].check_in_wait_minutes == pytest.approx(0.0)
    assert ordered[1].check_in_wait_minutes == pytest.approx(CHECK_IN_SERVICE_MINUTES)
    assert ordered[2].check_in_wait_minutes == pytest.approx(2 * CHECK_IN_SERVICE_MINUTES)
    assert result.summary["queues"]["check_in_counter"]["max_length"] == 2


def test_more_channels_reduce_waiting_for_same_arrivals():
    arrivals = make_arrivals(4, spacing_seconds=0)
    narrow = make_simulator(
        arrivals=arrivals, infrastructure=make_infrastructure(counters=1)
    ).run()
    wide = make_simulator(
        arrivals=arrivals, infrastructure=make_infrastructure(counters=4)
    ).run()

    narrow_wait = narrow.summary["waiting_times_minutes"]["check_in"]["mean"]
    wide_wait = wide.summary["waiting_times_minutes"]["check_in"]["mean"]
    assert wide_wait < narrow_wait
    assert wide_wait == pytest.approx(0.0)
    assert narrow.summary["queues"]["check_in_counter"]["max_length"] == 3
    assert wide.summary["queues"]["check_in_counter"]["max_length"] == 0


def test_missing_check_in_capacity_is_a_configuration_error():
    infrastructure = make_infrastructure(counters=0, lanes=1, waiting_units=1)
    with pytest.raises(FlowError, match="no operational check-in counter"):
        make_simulator(arrivals=make_arrivals(1), infrastructure=infrastructure)


def test_missing_security_capacity_is_a_configuration_error():
    infrastructure = make_infrastructure(counters=1, lanes=0, waiting_units=0)
    with pytest.raises(FlowError, match="no operational security lane"):
        make_simulator(arrivals=make_arrivals(1), infrastructure=infrastructure)


def _single_area_manager(capacity: int = 1) -> AirportInfrastructure:
    manager = make_infrastructure(counters=1, lanes=1, waiting_units=1)
    state = manager.state
    facilities = tuple(
        replace(facility, capacity=capacity)
        if facility.facility_type.value == "waiting_area"
        else facility
        for facility in state.facilities
    )
    return AirportInfrastructure(manager.catalog, replace(state, facilities=facilities))


def test_finite_waiting_area_blocks_upstream_and_release_admits():
    infrastructure = _single_area_manager(1)
    sim = make_simulator(
        arrivals=make_arrivals(2, spacing_seconds=0), infrastructure=infrastructure
    )
    sim.advance(START + timedelta(hours=2))
    states = {p.passenger_id: p.state for p in sim.passengers}
    assert states == {
        "PAX-000000": ProcessingState.WAITING_AREA,
        "PAX-000001": ProcessingState.BLOCKED_UPSTREAM,
    }
    assert sim.max_waiting_area_occupancy == 1
    assert sim.blocking_events == 1

    released = sim.release_waiting_area(["PAX-000000"])
    assert released == ("PAX-000000",)
    states = {p.passenger_id: p.state for p in sim.passengers}
    assert states["PAX-000001"] is ProcessingState.WAITING_AREA
    assert sim.max_waiting_area_occupancy == 1

    result = sim.run()
    assert result.summary["waiting_area"]["capacity_violations"] == 0
    assert result.summary["waiting_area"]["blocking_events"] == 1
    assert result.summary["waiting_area"]["occupancy_at_horizon"] == 1
    assert result.passengers[1].blocked_minutes is not None


def test_zero_waiting_area_capacity_blocks_everyone_without_violation():
    infrastructure = make_infrastructure(counters=1, lanes=1, waiting_units=0)
    sim = make_simulator(arrivals=make_arrivals(2), infrastructure=infrastructure)
    result = sim.run()
    assert result.summary["waiting_area"]["capacity"] == 0
    assert result.summary["waiting_area"]["blocking_events"] == 2
    assert result.summary["waiting_area"]["occupancy_at_horizon"] == 0
    assert result.summary["waiting_area"]["capacity_violations"] == 0
    assert result.summary["passengers"]["blocked_upstream_at_horizon"] == 2


def test_waiting_area_not_required_completes_without_storage():
    config = make_flow_config(waiting_area_required=False)
    infrastructure = make_infrastructure(counters=1, lanes=1, waiting_units=0)
    result = make_simulator(
        arrivals=make_arrivals(1), infrastructure=infrastructure, config=config
    ).run()
    assert result.passengers[0].state is ProcessingState.COMPLETED
    assert result.summary["passengers"]["completed_without_waiting_area"] == 1
    assert result.summary["passengers"]["completed_processing_at_horizon"] == 1


def test_horizon_leaves_passengers_explicitly_unresolved():
    start = START
    end = start + timedelta(minutes=5)
    arrivals = (
        AirportArrival(
            passenger=make_passenger(0, start + timedelta(minutes=4, seconds=30)),
            arrival_time=start + timedelta(minutes=4, seconds=30),
        ),
        AirportArrival(
            passenger=make_passenger(1, start + timedelta(minutes=4, seconds=55)),
            arrival_time=start + timedelta(minutes=4, seconds=55),
        ),
    )
    result = make_simulator(arrivals=arrivals, start=start, end=end).run()

    assert result.summary["passengers"]["unresolved_at_horizon"] == 2
    assert result.summary["passengers"]["in_service_at_horizon"] == 1
    assert result.summary["passengers"]["queued_at_horizon"] == 1
    assert result.summary["passengers"]["unresolved_by_stage"] == {
        "check_in_queue": 1,
        "check_in_service": 1,
    }
    for passenger in result.passengers:
        assert passenger.state is ProcessingState.UNRESOLVED
        assert passenger.unresolved_stage in {"check_in_queue", "check_in_service"}


def test_empty_population_has_defined_null_metrics():
    sim = make_simulator(arrivals=())
    result = sim.run()
    summary = result.summary
    assert summary["passengers"]["admitted_to_processing"] == 0
    assert summary["waiting_times_minutes"]["check_in"]["mean"] is None
    assert summary["waiting_times_minutes"]["check_in"]["p95"] is None
    assert summary["completion_rates"]["check_in_of_admitted"] is None
    assert summary["waiting_area"]["max_occupancy"] == 0
    assert len(summary["flow_fingerprint"]) == 64


def test_same_seed_reproduces_identical_flow():
    config = make_flow_config(lognormal=True)
    first = make_simulator(arrivals=make_arrivals(6), config=config, seed=11).run()
    second = make_simulator(arrivals=make_arrivals(6), config=config, seed=11).run()
    assert first.summary == second.summary
    assert first.summary["flow_fingerprint"] == second.summary["flow_fingerprint"]
    assert flow_fingerprint(first.passengers) == flow_fingerprint(second.passengers)


def test_different_seed_changes_service_realisation():
    config = make_flow_config(lognormal=True)
    first = make_simulator(arrivals=make_arrivals(10), config=config, seed=1).run()
    second = make_simulator(arrivals=make_arrivals(10), config=config, seed=2).run()
    assert first.summary["flow_fingerprint"] != second.summary["flow_fingerprint"]


def test_utilisation_uses_channel_minutes_as_denominator():
    sim = make_simulator(arrivals=make_arrivals(1))
    result = sim.run()
    check_in = result.summary["facilities"]["check_in_counter"]
    assert check_in["units"] == 1
    assert check_in["capacity_per_hour"] == 45
    assert check_in["available_channel_minutes"] == pytest.approx(120.0)
    assert check_in["busy_channel_minutes"] == pytest.approx(
        CHECK_IN_SERVICE_MINUTES, abs=1e-3
    )
    assert check_in["utilisation"] == pytest.approx(
        CHECK_IN_SERVICE_MINUTES / 120.0, abs=1e-4
    )


def test_stage_invariants_and_no_duplicate_processing():
    result = make_simulator(arrivals=make_arrivals(8, spacing_seconds=20)).run()
    for passenger in result.passengers:
        if passenger.check_in_service_completed is not None:
            assert passenger.check_in_service_started is not None
            assert (
                passenger.check_in_service_completed >= passenger.check_in_service_started
            )
        if passenger.security_service_started is not None:
            assert passenger.check_in_service_completed is not None
            assert (
                passenger.security_service_started
                >= passenger.check_in_service_completed
            )
        if passenger.waiting_area_entered is not None:
            assert passenger.security_service_completed is not None
            assert passenger.waiting_area_entered >= passenger.security_service_completed
        if passenger.state is ProcessingState.WAITING_AREA:
            assert passenger.unresolved_stage is None

    ids = [p.passenger_id for p in result.passengers]
    assert len(ids) == len(set(ids))


def test_check_in_skipped_for_passengers_probability_zero_without_baggage():
    config = make_flow_config(check_in_probability=0.0, check_in_if_baggage=True)
    arrivals = (
        AirportArrival(
            passenger=make_passenger(0, START, baggage_required=False),
            arrival_time=START,
        ),
        AirportArrival(
            passenger=make_passenger(1, START, baggage_required=True),
            arrival_time=START,
        ),
    )
    result = make_simulator(
        arrivals=arrivals, infrastructure=make_infrastructure(counters=1), config=config
    ).run()
    no_bag, bag = result.passengers
    assert no_bag.requires_check_in is False
    assert no_bag.check_in_service_started is None
    assert no_bag.security_service_started is not None
    assert bag.requires_check_in is True
    assert bag.check_in_service_started is not None


def test_advance_requires_valid_horizon_point():
    sim = make_simulator(arrivals=make_arrivals(1))
    with pytest.raises(FlowError):
        sim.advance(START)
    with pytest.raises(FlowError):
        sim.advance(START + timedelta(hours=3))
