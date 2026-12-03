from datetime import date, datetime, timezone

import pytest

from simulation.passengers.models import (
    CandidateItinerary,
    GenerationMetadata,
    ItineraryLeg,
    Passenger,
    PassengerCategory,
    PassengerStatus,
    PassengerValidationError,
)

UTC = timezone.utc


def metadata(**overrides):
    values = dict(
        scenario_id="test_scenario",
        seed=42,
        sequence=0,
        tick_index=0,
        demand_rate_per_day=10.0,
        category_probability=0.4,
    )
    values.update(overrides)
    return GenerationMetadata(**values)


def itinerary(origin="DEL", destination="BOM", distance=1150.0):
    return CandidateItinerary(legs=(ItineraryLeg(origin, destination, distance),))


def make_passenger(**overrides):
    values = dict(
        passenger_id="PAX-000001",
        origin="DEL",
        destination="BOM",
        requested_travel_date=date(2026, 6, 10),
        preferred_departure_time=datetime(2026, 6, 10, 9, 0, tzinfo=UTC),
        category=PassengerCategory.LEISURE,
        willingness_to_pay=7500.0,
        booking_time=datetime(2026, 6, 1, 12, 0, tzinfo=UTC),
        baggage_required=True,
        connection_preference=False,
        status=PassengerStatus.ITINERARY_AVAILABLE,
        metadata=metadata(),
        itinerary=itinerary(),
        price_sensitivity=1.4,
        schedule_flexibility_minutes=240,
    )
    values.update(overrides)
    return Passenger(**values)


def test_valid_passenger_and_flattened_record():
    passenger = make_passenger()
    assert passenger.lead_time_hours == 213.0
    record = passenger.to_record()
    assert record["passenger_id"] == "PAX-000001"
    assert record["category"] == "leisure"
    assert record["status"] == "itinerary_available"
    assert record["itinerary"] == "DEL>BOM"
    assert record["connections"] == 0


def test_connecting_passenger_requires_one_stop_itinerary():
    two_legs = CandidateItinerary(
        legs=(
            ItineraryLeg("DEL", "BLR", 1708.87),
            ItineraryLeg("BLR", "MAA", 267.75),
        )
    )
    passenger = make_passenger(
        destination="MAA",
        category=PassengerCategory.CONNECTING,
        connection_preference=True,
        itinerary=two_legs,
    )
    assert passenger.itinerary.connections == 1


@pytest.mark.parametrize(
    "overrides",
    [
        {"passenger_id": "PAX-1"},
        {"origin": "del"},
        {"origin": "BOM"},
        {"willingness_to_pay": 0},
        {"willingness_to_pay": float("nan")},
        {"booking_time": datetime(2026, 6, 1, 12, 0)},
        {"preferred_departure_time": datetime(2026, 6, 1, 11, 0, tzinfo=UTC)},
        {"requested_travel_date": date(2026, 6, 11)},
        {"status": PassengerStatus.UNSERVED, "unserved_reason": None},
        {"category": PassengerCategory.CONNECTING, "connection_preference": False},
        {"itinerary": itinerary(destination="BLR")},
        {"itinerary": None},
        {"metadata": {"scenario_id": "x"}},
        {"price_sensitivity": 0},
        {"schedule_flexibility_minutes": -1},
    ],
)
def test_invalid_passenger_data_is_rejected(overrides):
    with pytest.raises(PassengerValidationError):
        make_passenger(**overrides)


def test_unserved_demand_carries_reason_and_no_itinerary():
    passenger = make_passenger(
        status=PassengerStatus.UNSERVED,
        itinerary=None,
        unserved_reason="no_feasible_connection",
        category=PassengerCategory.CONNECTING,
        connection_preference=True,
    )
    assert passenger.status is PassengerStatus.UNSERVED
    with pytest.raises(PassengerValidationError):
        make_passenger(
            status=PassengerStatus.UNSERVED,
            itinerary=itinerary(),
            unserved_reason="no_feasible_connection",
        )


def test_generation_metadata_rejects_invalid_values():
    with pytest.raises(PassengerValidationError):
        metadata(sequence=-1)
    with pytest.raises(PassengerValidationError):
        metadata(category_probability=1.5)


def test_itinerary_rejects_non_contiguous_legs():
    with pytest.raises(PassengerValidationError):
        CandidateItinerary(
            legs=(
                ItineraryLeg("DEL", "BLR", 1700),
                ItineraryLeg("BOM", "GOI", 400),
            )
        )
