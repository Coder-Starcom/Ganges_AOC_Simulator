"""Flight schedule, gate allocation and boarding (Milestone 5).

The runner is intentionally not imported here so that the scenario loader can
import the schedule types without pulling in the flow orchestration.
"""

from simulation.flights.boarding import (
    BoardingResult,
    FlightOutcome,
    PassengerBoarding,
    PassengerOutcome,
    board_passengers,
    boarding_fingerprint,
)
from simulation.flights.gates import (
    GateAllocation,
    GateAllocationResult,
    GateError,
    allocate_gates,
    find_conflicts,
    gate_utilisation,
)
from simulation.flights.schedule import (
    Flight,
    FlightOperationsConfig,
    FlightScheduleError,
    FlightStatus,
)

__all__ = [
    "BoardingResult",
    "Flight",
    "FlightOperationsConfig",
    "FlightOutcome",
    "FlightScheduleError",
    "FlightStatus",
    "GateAllocation",
    "GateAllocationResult",
    "GateError",
    "PassengerBoarding",
    "PassengerOutcome",
    "allocate_gates",
    "board_passengers",
    "boarding_fingerprint",
    "find_conflicts",
    "gate_utilisation",
]
