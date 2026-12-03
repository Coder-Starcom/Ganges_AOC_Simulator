"""Validated configuration for airport passenger processing.

All numeric assumptions here are synthetic. Service times are derived from the
Milestone 3 facility capacity so that a counter or lane's declared throughput is
the authority on how fast it processes passengers; the configuration only
chooses the *variability* of service time, not an unrelated mean.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum

from simulation.infrastructure.facilities import FacilityType

FLOW_KEYS = {
    "arrivals",
    "service_times",
    "check_in_probability",
    "check_in_if_baggage",
    "security_required",
    "waiting_area_required",
}
ARRIVAL_KEYS = {
    "mode",
    "offset_mean_minutes",
    "offset_sd_minutes",
    "offset_min_minutes",
    "offset_max_minutes",
}
SERVICE_KEYS = {"distribution", "coefficient_of_variation"}
ALLOWED_SERVICE_TYPES = {FacilityType.CHECK_IN_COUNTER, FacilityType.SECURITY_LANE}


class FlowError(ValueError):
    """Raised when a flow configuration or simulation input is invalid."""


class ArrivalMode(str, Enum):
    """How a Milestone 2 demand request becomes an airport arrival."""

    REQUEST_TIME = "request_time"
    """Arrive at the request's generation time plus a synthetic offset.

    Milestone 2 does not produce an airport arrival timetable, so this adapter
    explicitly reuses ``Passenger.booking_time`` as the arrival clock rather than
    inferring an unverified departure time.
    """


class ServiceDistribution(str, Enum):
    DETERMINISTIC = "deterministic"
    LOGNORMAL = "lognormal"


def _finite(value: object, name: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise FlowError(f"{name} must be numeric")
    amount = float(value)
    if not math.isfinite(amount):
        raise FlowError(f"{name} must be finite")
    return amount


@dataclass(frozen=True, slots=True)
class ArrivalConfig:
    mode: ArrivalMode
    offset_mean_minutes: float
    offset_sd_minutes: float
    offset_min_minutes: float
    offset_max_minutes: float

    def __post_init__(self):
        if not isinstance(self.mode, ArrivalMode):
            raise FlowError("arrival mode must be an ArrivalMode")
        mean = _finite(self.offset_mean_minutes, "offset_mean_minutes")
        sd = _finite(self.offset_sd_minutes, "offset_sd_minutes")
        low = _finite(self.offset_min_minutes, "offset_min_minutes")
        high = _finite(self.offset_max_minutes, "offset_max_minutes")
        if sd < 0:
            raise FlowError("offset_sd_minutes must be non-negative")
        if low >= high:
            raise FlowError("offset_min_minutes must be below offset_max_minutes")
        if not low <= mean <= high:
            raise FlowError("offset_mean_minutes must lie within the offset bounds")

    def to_dict(self) -> dict:
        return {
            "mode": self.mode.value,
            "offset_mean_minutes": float(self.offset_mean_minutes),
            "offset_sd_minutes": float(self.offset_sd_minutes),
            "offset_min_minutes": float(self.offset_min_minutes),
            "offset_max_minutes": float(self.offset_max_minutes),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ArrivalConfig":
        if not isinstance(data, dict):
            raise FlowError("flow.arrivals must be an object")
        unknown = set(data) - ARRIVAL_KEYS
        if unknown:
            raise FlowError(f"unknown flow.arrivals keys: {sorted(unknown)}")
        missing = ARRIVAL_KEYS - set(data)
        if missing:
            raise FlowError(f"missing flow.arrivals keys: {sorted(missing)}")
        try:
            mode = ArrivalMode(data["mode"])
        except ValueError as exc:
            raise FlowError(f"unknown arrival mode: {data['mode']!r}") from exc
        return cls(
            mode=mode,
            offset_mean_minutes=data["offset_mean_minutes"],
            offset_sd_minutes=data["offset_sd_minutes"],
            offset_min_minutes=data["offset_min_minutes"],
            offset_max_minutes=data["offset_max_minutes"],
        )


@dataclass(frozen=True, slots=True)
class ServiceTimeConfig:
    """Variability around the service mean implied by facility capacity."""

    distribution: ServiceDistribution
    coefficient_of_variation: float = 0.0

    def __post_init__(self):
        if not isinstance(self.distribution, ServiceDistribution):
            raise FlowError("service distribution must be a ServiceDistribution")
        cv = _finite(self.coefficient_of_variation, "coefficient_of_variation")
        if cv < 0:
            raise FlowError("coefficient_of_variation must be non-negative")
        if self.distribution is ServiceDistribution.DETERMINISTIC and cv != 0:
            raise FlowError(
                "deterministic service times require coefficient_of_variation 0"
            )
        if self.distribution is ServiceDistribution.LOGNORMAL:
            if cv <= 0:
                raise FlowError(
                    "lognormal service times require a positive coefficient_of_variation"
                )
            if cv > 5:
                raise FlowError("coefficient_of_variation is unreasonably large")

    def to_dict(self) -> dict:
        return {
            "distribution": self.distribution.value,
            "coefficient_of_variation": float(self.coefficient_of_variation),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ServiceTimeConfig":
        if not isinstance(data, dict):
            raise FlowError("each service_times entry must be an object")
        unknown = set(data) - SERVICE_KEYS
        if unknown:
            raise FlowError(f"unknown service_times keys: {sorted(unknown)}")
        missing = SERVICE_KEYS - set(data)
        if missing:
            raise FlowError(f"missing service_times keys: {sorted(missing)}")
        try:
            distribution = ServiceDistribution(data["distribution"])
        except ValueError as exc:
            raise FlowError(
                f"unknown service distribution: {data['distribution']!r}"
            ) from exc
        return cls(
            distribution=distribution,
            coefficient_of_variation=data["coefficient_of_variation"],
        )


@dataclass(frozen=True, slots=True)
class FlowConfig:
    arrivals: ArrivalConfig
    service_times: dict[FacilityType, ServiceTimeConfig]
    check_in_probability: float = 1.0
    check_in_if_baggage: bool = True
    security_required: bool = True
    waiting_area_required: bool = True

    def __post_init__(self):
        if not isinstance(self.arrivals, ArrivalConfig):
            raise FlowError("arrivals must be an ArrivalConfig")
        if not isinstance(self.service_times, dict):
            raise FlowError("service_times must be a mapping")
        for facility_type, config in self.service_times.items():
            if not isinstance(facility_type, FacilityType):
                raise FlowError(f"unknown service facility type: {facility_type!r}")
            if facility_type not in ALLOWED_SERVICE_TYPES:
                raise FlowError(
                    f"service times are not defined for {facility_type.value}; "
                    "only check-in counters and security lanes process passengers"
                )
            if not isinstance(config, ServiceTimeConfig):
                raise FlowError("every service_times value must be ServiceTimeConfig")

        probability = _finite(self.check_in_probability, "check_in_probability")
        if not 0 <= probability <= 1:
            raise FlowError("check_in_probability must be in [0, 1]")
        for name in ("check_in_if_baggage", "security_required", "waiting_area_required"):
            if not isinstance(getattr(self, name), bool):
                raise FlowError(f"{name} must be a bool")

        check_in_possible = probability > 0 or self.check_in_if_baggage
        if check_in_possible and FacilityType.CHECK_IN_COUNTER not in self.service_times:
            raise FlowError(
                "check-in can be required, so service_times must define check_in_counter"
            )
        if self.security_required and FacilityType.SECURITY_LANE not in self.service_times:
            raise FlowError(
                "security_required is true, so service_times must define security_lane"
            )

    def service_config(self, facility_type: FacilityType) -> ServiceTimeConfig:
        try:
            return self.service_times[facility_type]
        except KeyError as exc:
            raise FlowError(
                f"no service-time configuration for {facility_type.value}"
            ) from exc

    def to_dict(self) -> dict:
        return {
            "arrivals": self.arrivals.to_dict(),
            "service_times": {
                facility_type.value: self.service_times[facility_type].to_dict()
                for facility_type in FacilityType
                if facility_type in self.service_times
            },
            "check_in_probability": float(self.check_in_probability),
            "check_in_if_baggage": self.check_in_if_baggage,
            "security_required": self.security_required,
            "waiting_area_required": self.waiting_area_required,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "FlowConfig":
        if not isinstance(data, dict):
            raise FlowError("flow must be a JSON object")
        unknown = set(data) - FLOW_KEYS
        if unknown:
            raise FlowError(f"unknown flow keys: {sorted(unknown)}")
        missing = FLOW_KEYS - set(data)
        if missing:
            raise FlowError(f"missing flow keys: {sorted(missing)}")

        raw_services = data["service_times"]
        if not isinstance(raw_services, dict):
            raise FlowError("service_times must be an object")
        service_times: dict[FacilityType, ServiceTimeConfig] = {}
        for name, raw_config in raw_services.items():
            try:
                facility_type = FacilityType(name)
            except ValueError as exc:
                raise FlowError(f"unknown service facility type: {name!r}") from exc
            service_times[facility_type] = ServiceTimeConfig.from_dict(raw_config)

        return cls(
            arrivals=ArrivalConfig.from_dict(data["arrivals"]),
            service_times=service_times,
            check_in_probability=data["check_in_probability"],
            check_in_if_baggage=data["check_in_if_baggage"],
            security_required=data["security_required"],
            waiting_area_required=data["waiting_area_required"],
        )
