from datetime import datetime, timedelta, timezone

import pytest

from simulation.flights.boarding import (
    PassengerOutcome,
    board_passengers,
    boarding_fingerprint,
)
from simulation.flights.gates import allocate_gates
from simulation.flights.schedule import FlightOperationsConfig
from simulation.operations.arrivals import ArrivalBuildResult
from simulation.operations.flow import FlowPassenger, FlowResult, ProcessingState
from tests.operations.flow_helpers import make_infrastructure, make_passenger

START = datetime(2026, 6, 1, 0, 0, tzinfo=timezone.utc)
END = START + timedelta(hours=8)
DEPARTURE = START + timedelta(hours=6)


def schedule(specs, *, lead=40, close=10, before=50, after=20):
    return FlightOperationsConfig.from_dict(
        {
            "boarding_lead_minutes": lead,
            "boarding_close_minutes": close,
            "gate_occupancy_before_minutes": before,
            "gate_occupancy_after_minutes": after,
            "flights": [
                {
                    "flight_id": flight_id,
                    "origin": "DEL",
                    "destination": destination,
                    "scheduled_departure": departure.isoformat(),
                    "seat_capacity": capacity,
                }
                for flight_id, destination, departure, capacity in specs
            ],
        }
    )


def flow_passenger(index: int, destination: str, entry: datetime | None):
    passenger = make_passenger(index, entry or START, destination=destination)
    flow = FlowPassenger(
        passenger=passenger,
        arrival_time=entry or START,
        requires_check_in=True,
        state=ProcessingState.WAITING_AREA if entry else ProcessingState.UNRESOLVED,
    )
    flow.waiting_area_entered = entry
    if entry is None:
        flow.unresolved_stage = "check_in_queue"
    return flow


def flow_result(passengers):
    return FlowResult(
        scenario_id="test",
        seed=1,
        start=START,
        end=END,
        summary={},
        passengers=tuple(passengers),
        arrivals=ArrivalBuildResult((), 0, 0, 0, 0, 0),
    )


def run_boarding(passengers, specs, *, gates=2, **schedule_kwargs):
    config = schedule(specs, **schedule_kwargs)
    infrastructure = make_infrastructure(counters=1, lanes=1, waiting_units=1, gates=gates)
    allocation = allocate_gates(config, infrastructure)
    return board_passengers(flow_result(passengers), config, allocation)


def test_eligible_passenger_boards_during_window():
    entry = START + timedelta(hours=2)
    result = run_boarding([flow_passenger(0, "BLR", entry)], [("GA101", "BLR", DEPARTURE, 180)])
    outcome = result.passengers[0]
    assert outcome.outcome is PassengerOutcome.BOARDED
    assert outcome.flight_id == "GA101"
    assert outcome.boarded_at == max(entry, DEPARTURE - timedelta(minutes=40))
    flight = result.flights[0]
    assert flight.boarded == 1
    assert flight.eligible == 1
    assert flight.last_boarded_at == outcome.boarded_at
    assert flight.boarding_minutes_before_departure == pytest.approx(40.0)
    assert flight.load_factor == pytest.approx(1 / 180, abs=1e-6)


def test_capacity_limits_and_fifo_order():
    entries = [START + timedelta(hours=1)] * 3
    passengers = [flow_passenger(index, "BLR", entry) for index, entry in enumerate(entries)]
    result = run_boarding(
        passengers,
        [("GA101", "BLR", DEPARTURE, 2)],
    )
    outcomes = {p.passenger_id: p.outcome for p in result.passengers}
    assert outcomes == {
        "PAX-000000": PassengerOutcome.BOARDED,
        "PAX-000001": PassengerOutcome.BOARDED,
        "PAX-000002": PassengerOutcome.NO_SEAT,
    }
    assert result.flights[0].eligible == 3
    assert result.flights[0].boarded == 2


def test_earlier_post_security_passenger_boards_first():
    early = flow_passenger(5, "BLR", START + timedelta(hours=1))
    late = flow_passenger(1, "BLR", START + timedelta(hours=2))
    result = run_boarding([late, early], [("GA101", "BLR", DEPARTURE, 1)])
    boarded = [p for p in result.passengers if p.outcome is PassengerOutcome.BOARDED]
    assert [p.passenger_id for p in boarded] == ["PAX-000005"]


def test_equal_entry_time_tie_breaks_by_passenger_id():
    first = flow_passenger(7, "BLR", START + timedelta(hours=1))
    second = flow_passenger(2, "BLR", START + timedelta(hours=1))
    result = run_boarding([first, second], [("GA101", "BLR", DEPARTURE, 1)])
    boarded = [p for p in result.passengers if p.outcome is PassengerOutcome.BOARDED]
    assert [p.passenger_id for p in boarded] == ["PAX-000002"]


def test_late_passenger_is_reported_separately():
    entry = DEPARTURE - timedelta(minutes=5)  # after boarding close (departure - 10)
    result = run_boarding([flow_passenger(0, "BLR", entry)], [("GA101", "BLR", DEPARTURE, 180)])
    assert result.passengers[0].outcome is PassengerOutcome.LATE_BOARDING
    assert result.flights[0].boarded == 0


def test_no_scheduled_flight_is_reported():
    result = run_boarding(
        [flow_passenger(0, "VIE", START + timedelta(hours=1))],
        [("GA101", "BLR", DEPARTURE, 180)],
    )
    assert result.passengers[0].outcome is PassengerOutcome.NO_SCHEDULED_FLIGHT


def test_ungated_flight_yields_no_gate_outcome():
    result = run_boarding(
        [flow_passenger(0, "BLR", START + timedelta(hours=1))],
        [("GA101", "BLR", DEPARTURE, 180)],
        gates=0,
    )
    assert result.flights[0].gate_id is None
    assert result.passengers[0].outcome is PassengerOutcome.NO_GATE


def test_unresolved_passenger_is_not_processed_and_not_double_counted():
    processed = flow_passenger(0, "BLR", START + timedelta(hours=1))
    unresolved = flow_passenger(1, "BLR", None)
    result = run_boarding([processed, unresolved], [("GA101", "BLR", DEPARTURE, 180)])
    outcomes = {p.passenger_id: p.outcome for p in result.passengers}
    assert outcomes["PAX-000001"] is PassengerOutcome.NOT_PROCESSED
    assert result.post_security_passengers == 1
    assert result.flights[0].still_processing_at_close == 1


def test_passengers_never_match_a_different_destination():
    blr = flow_passenger(0, "BLR", START + timedelta(hours=1))
    atq = flow_passenger(1, "ATQ", START + timedelta(hours=1))
    result = run_boarding(
        [blr, atq],
        [("GA101", "BLR", DEPARTURE, 180), ("GA102", "ATQ", DEPARTURE, 180)],
    )
    by_id = {p.passenger_id: p for p in result.passengers}
    assert by_id["PAX-000000"].flight_id == "GA101"
    assert by_id["PAX-000001"].flight_id == "GA102"


def test_outcomes_sum_to_admitted_passengers():
    passengers = [
        flow_passenger(0, "BLR", START + timedelta(hours=1)),
        flow_passenger(1, "BLR", START + timedelta(hours=2)),
        flow_passenger(2, "VIE", START + timedelta(hours=1)),
        flow_passenger(3, "BLR", None),
    ]
    result = run_boarding(
        passengers, [("GA101", "BLR", DEPARTURE, 1)], gates=1
    )
    counts = result.outcome_counts()
    assert sum(counts.values()) == len(passengers)
    assert counts["boarded"] == 1
    assert counts["no_seat"] == 1
    assert counts["late_boarding"] == 0
    assert counts["no_scheduled_flight"] == 1
    assert counts["not_processed"] == 1


def test_boarding_fingerprint_is_deterministic():
    passengers = [flow_passenger(0, "BLR", START + timedelta(hours=1))]
    first = run_boarding(passengers, [("GA101", "BLR", DEPARTURE, 180)])
    second = run_boarding(passengers, [("GA101", "BLR", DEPARTURE, 180)])
    assert boarding_fingerprint(first) == boarding_fingerprint(second)
