import pytest

from simulation.passengers.categories import (
    CATEGORY_PROFILES,
    LEAD_TIME_BUCKETS,
    effective_lead_time_weights,
    normalised_hour_weights,
    profile_for,
)
from simulation.passengers.models import PassengerCategory, PassengerValidationError


def test_every_category_has_a_distinct_behavioural_profile():
    assert set(CATEGORY_PROFILES) == set(PassengerCategory)
    assert len({p.wtp_mean_inr for p in CATEGORY_PROFILES.values()}) >= 4
    assert len({p.price_sensitivity for p in CATEGORY_PROFILES.values()}) >= 4
    assert len({p.lead_time_weights["0-1d"] for p in CATEGORY_PROFILES.values()}) >= 4


def test_business_has_higher_wtp_and_lower_price_sensitivity_than_leisure():
    leisure = profile_for(PassengerCategory.LEISURE)
    business = profile_for(PassengerCategory.BUSINESS)
    assert business.wtp_mean_inr > leisure.wtp_mean_inr
    assert business.price_sensitivity < leisure.price_sensitivity
    assert business.schedule_flexibility_minutes < leisure.schedule_flexibility_minutes


def test_early_and_late_bookers_have_opposite_lead_time_shapes():
    early = profile_for(PassengerCategory.EARLY_BOOKER)
    late = profile_for(PassengerCategory.LATE_BOOKER)
    assert early.lead_time_weights["30+d"] > early.lead_time_weights["0-1d"]
    assert late.lead_time_weights["0-1d"] > late.lead_time_weights["30+d"]
    assert early.lead_time_weights["30+d"] > late.lead_time_weights["30+d"]


def test_only_connecting_requires_a_connection():
    assert profile_for(PassengerCategory.CONNECTING).requires_connection is True
    for category in PassengerCategory:
        if category is not PassengerCategory.CONNECTING:
            assert profile_for(category).requires_connection is False


def test_lead_time_weights_are_normalised_and_multipliers_shift_them():
    profile = profile_for(PassengerCategory.LEISURE)
    base = effective_lead_time_weights(profile)
    assert set(base) == set(LEAD_TIME_BUCKETS)
    assert abs(sum(base.values()) - 1.0) < 1e-12

    shifted = effective_lead_time_weights(profile, {"0-1d": 10.0})
    assert shifted["0-1d"] > base["0-1d"]
    assert abs(sum(shifted.values()) - 1.0) < 1e-12


def test_unknown_lead_time_multiplier_is_rejected():
    with pytest.raises(PassengerValidationError):
        effective_lead_time_weights(profile_for(PassengerCategory.LEISURE), {"bogus": 1.0})


def test_hour_weights_cover_all_24_hours_and_normalise():
    for category in PassengerCategory:
        weights = normalised_hour_weights(profile_for(category))
        assert len(weights) == 24
        assert abs(sum(weights) - 1.0) < 1e-12
        assert all(weight >= 0 for weight in weights)
