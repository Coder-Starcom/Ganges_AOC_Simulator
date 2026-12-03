"""Passenger category behaviour.

Categories are more than labels: every category changes willingness to pay,
price sensitivity, schedule flexibility, baggage probability, connection
requirement, booking lead time and preferred departure hours. All values are
synthetic assumptions, not observed market research.
"""

from __future__ import annotations

from dataclasses import dataclass

from simulation.passengers.models import PassengerCategory, PassengerValidationError

LEAD_TIME_BUCKETS: dict[str, tuple[float, float]] = {
    "0-1d": (0.0, 24.0),
    "1-3d": (24.0, 72.0),
    "3-7d": (72.0, 168.0),
    "7-14d": (168.0, 336.0),
    "14-30d": (336.0, 720.0),
    "30+d": (720.0, 2160.0),
}


@dataclass(frozen=True, slots=True)
class CategoryProfile:
    category: PassengerCategory
    display_name: str
    wtp_mean_inr: float
    wtp_sigma: float
    price_sensitivity: float
    schedule_flexibility_minutes: int
    baggage_probability: float
    requires_connection: bool
    lead_time_weights: dict[str, float]
    preferred_departure_hour_weights: tuple[float, ...]
    description: str

    def __post_init__(self):
        if self.wtp_mean_inr <= 0:
            raise PassengerValidationError("wtp_mean_inr must be positive")
        if self.wtp_sigma <= 0:
            raise PassengerValidationError("wtp_sigma must be positive")
        if self.price_sensitivity <= 0:
            raise PassengerValidationError("price_sensitivity must be positive")
        if self.schedule_flexibility_minutes < 0:
            raise PassengerValidationError("schedule_flexibility_minutes must be non-negative")
        if not 0 <= self.baggage_probability <= 1:
            raise PassengerValidationError("baggage_probability must be in [0, 1]")
        if set(self.lead_time_weights) != set(LEAD_TIME_BUCKETS):
            raise PassengerValidationError("lead_time_weights must cover every lead-time bucket")
        if any(weight < 0 for weight in self.lead_time_weights.values()):
            raise PassengerValidationError("lead_time_weights must be non-negative")
        if sum(self.lead_time_weights.values()) <= 0:
            raise PassengerValidationError("lead_time_weights must have positive mass")
        if len(self.preferred_departure_hour_weights) != 24:
            raise PassengerValidationError("preferred departure weights must cover 24 hours")
        if any(weight < 0 for weight in self.preferred_departure_hour_weights):
            raise PassengerValidationError("preferred departure weights must be non-negative")
        if sum(self.preferred_departure_hour_weights) <= 0:
            raise PassengerValidationError("preferred departure weights need positive mass")


# Rounded, hand-set shapes. They are deliberately simple and documented as synthetic.
_EARLY_DAY = (0.2, 0.1, 0.1, 0.1, 0.2, 0.6, 1.4, 1.8, 1.5, 1.1, 0.9, 0.8,
              0.8, 0.8, 0.8, 0.9, 1.1, 1.5, 1.8, 1.6, 1.2, 0.9, 0.6, 0.3)
_BUSINESS_PEAKS = (0.1, 0.1, 0.1, 0.1, 0.2, 0.7, 1.8, 2.2, 2.0, 1.1, 0.8, 0.7,
                   0.8, 0.9, 0.9, 1.0, 1.3, 1.9, 2.0, 1.6, 1.0, 0.6, 0.3, 0.1)
_BROAD_DAY = (0.4, 0.3, 0.2, 0.2, 0.3, 0.5, 0.8, 1.0, 1.1, 1.1, 1.1, 1.1,
              1.1, 1.1, 1.1, 1.0, 1.0, 1.0, 1.0, 0.9, 0.8, 0.7, 0.6, 0.5)
_EVENING = (0.2, 0.1, 0.1, 0.1, 0.1, 0.2, 0.5, 0.7, 0.9, 1.0, 1.0, 1.0,
            1.0, 1.1, 1.2, 1.4, 1.6, 2.0, 2.2, 2.0, 1.7, 1.2, 0.7, 0.3)


CATEGORY_PROFILES: dict[PassengerCategory, CategoryProfile] = {
    PassengerCategory.LEISURE: CategoryProfile(
        category=PassengerCategory.LEISURE,
        display_name="Leisure",
        wtp_mean_inr=7_500.0,
        wtp_sigma=0.38,
        price_sensitivity=1.40,
        schedule_flexibility_minutes=240,
        baggage_probability=0.72,
        requires_connection=False,
        lead_time_weights={
            "0-1d": 0.03,
            "1-3d": 0.10,
            "3-7d": 0.22,
            "7-14d": 0.30,
            "14-30d": 0.27,
            "30+d": 0.08,
        },
        preferred_departure_hour_weights=_EARLY_DAY,
        description="Price-sensitive, flexible, plans weeks ahead, often checks baggage.",
    ),
    PassengerCategory.BUSINESS: CategoryProfile(
        category=PassengerCategory.BUSINESS,
        display_name="Business",
        wtp_mean_inr=22_000.0,
        wtp_sigma=0.30,
        price_sensitivity=0.45,
        schedule_flexibility_minutes=45,
        baggage_probability=0.55,
        requires_connection=False,
        lead_time_weights={
            "0-1d": 0.20,
            "1-3d": 0.30,
            "3-7d": 0.25,
            "7-14d": 0.15,
            "14-30d": 0.08,
            "30+d": 0.02,
        },
        preferred_departure_hour_weights=_BUSINESS_PEAKS,
        description="Time-sensitive, high willingness to pay, books close to departure.",
    ),
    PassengerCategory.EARLY_BOOKER: CategoryProfile(
        category=PassengerCategory.EARLY_BOOKER,
        display_name="Early booker",
        wtp_mean_inr=6_200.0,
        wtp_sigma=0.32,
        price_sensitivity=1.50,
        schedule_flexibility_minutes=300,
        baggage_probability=0.75,
        requires_connection=False,
        lead_time_weights={
            "0-1d": 0.00,
            "1-3d": 0.02,
            "3-7d": 0.08,
            "7-14d": 0.20,
            "14-30d": 0.35,
            "30+d": 0.35,
        },
        preferred_departure_hour_weights=_BROAD_DAY,
        description="Very price-led; generates demand well before departure.",
    ),
    PassengerCategory.LATE_BOOKER: CategoryProfile(
        category=PassengerCategory.LATE_BOOKER,
        display_name="Late booker",
        wtp_mean_inr=14_000.0,
        wtp_sigma=0.42,
        price_sensitivity=0.80,
        schedule_flexibility_minutes=60,
        baggage_probability=0.65,
        requires_connection=False,
        lead_time_weights={
            "0-1d": 0.35,
            "1-3d": 0.35,
            "3-7d": 0.18,
            "7-14d": 0.08,
            "14-30d": 0.03,
            "30+d": 0.01,
        },
        preferred_departure_hour_weights=_EVENING,
        description="Generates demand close to departure and accepts fewer alternatives.",
    ),
    PassengerCategory.CONNECTING: CategoryProfile(
        category=PassengerCategory.CONNECTING,
        display_name="Connecting",
        wtp_mean_inr=10_500.0,
        wtp_sigma=0.34,
        price_sensitivity=1.10,
        schedule_flexibility_minutes=120,
        baggage_probability=0.70,
        requires_connection=True,
        lead_time_weights={
            "0-1d": 0.05,
            "1-3d": 0.15,
            "3-7d": 0.25,
            "7-14d": 0.27,
            "14-30d": 0.22,
            "30+d": 0.06,
        },
        preferred_departure_hour_weights=_BROAD_DAY,
        description="Requires a feasible one-stop itinerary; unserved if none exists.",
    ),
}


def profile_for(category: PassengerCategory) -> CategoryProfile:
    try:
        return CATEGORY_PROFILES[category]
    except KeyError as exc:
        raise PassengerValidationError(f"unknown passenger category: {category!r}") from exc


def effective_lead_time_weights(
    profile: CategoryProfile, multipliers: dict[str, float] | None = None
) -> dict[str, float]:
    """Combine profile lead-time weights with scenario multipliers and normalise."""
    multipliers = multipliers or {}
    unknown = set(multipliers) - set(LEAD_TIME_BUCKETS)
    if unknown:
        raise PassengerValidationError(f"unknown lead-time multiplier keys: {sorted(unknown)}")
    combined: dict[str, float] = {}
    for bucket, weight in profile.lead_time_weights.items():
        multiplier = float(multipliers.get(bucket, 1.0))
        if multiplier <= 0:
            raise PassengerValidationError(
                f"lead-time multiplier for {bucket} must be positive"
            )
        combined[bucket] = weight * multiplier
    total = sum(combined.values())
    if total <= 0:
        raise PassengerValidationError("lead-time weights have zero total after multipliers")
    return {bucket: value / total for bucket, value in combined.items()}


def normalised_hour_weights(profile: CategoryProfile) -> tuple[float, ...]:
    total = sum(profile.preferred_departure_hour_weights)
    return tuple(weight / total for weight in profile.preferred_departure_hour_weights)
