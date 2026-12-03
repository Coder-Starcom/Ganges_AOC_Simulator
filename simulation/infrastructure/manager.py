"""Convenience facade that holds one airport's infrastructure state.

The manager is a thin, validating wrapper: it delegates every operation to the
pure functions in ``state.py`` and only replaces its stored state after the
operation succeeds. It contains no printing, no file access and no wall-clock
logic, so tests and later milestones can drive it directly.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from simulation.infrastructure.config import InfrastructureConfig
from simulation.infrastructure.facilities import (
    FacilityCatalog,
    FacilityType,
    InfrastructureError,
)
from simulation.infrastructure.state import (
    ActionReceipt,
    ActionType,
    ConstructionAction,
    InfrastructureState,
    apply_action,
    build_initial_state,
)

if TYPE_CHECKING:  # pragma: no cover - typing only
    from simulation.airport.network import AirportNetwork
    from simulation.scenario import Scenario


class AirportInfrastructure:
    """Mutable owner of an immutable ``InfrastructureState``."""

    def __init__(self, catalog: FacilityCatalog, state: InfrastructureState):
        if not isinstance(catalog, FacilityCatalog):
            raise InfrastructureError("catalog must be a FacilityCatalog")
        if not isinstance(state, InfrastructureState):
            raise InfrastructureError("state must be an InfrastructureState")
        self._catalog = catalog
        self._state = state

    @property
    def catalog(self) -> FacilityCatalog:
        return self._catalog

    @property
    def state(self) -> InfrastructureState:
        return self._state

    @property
    def airport(self):
        return self._state.airport

    @property
    def economy(self):
        return self._state.economy

    @property
    def facilities(self):
        return self._state.facilities

    @classmethod
    def from_config(
        cls, config: InfrastructureConfig, catalog: FacilityCatalog | None = None
    ) -> "AirportInfrastructure":
        catalog = catalog or FacilityCatalog.load()
        return cls(catalog, build_initial_state(config, catalog))

    @classmethod
    def from_scenario(
        cls,
        scenario: "Scenario",
        catalog: FacilityCatalog | None = None,
        network: "AirportNetwork | None" = None,
    ) -> "AirportInfrastructure":
        """Build the initial infrastructure described by a scenario.

        When a network is supplied, the airport code must exist in the
        validated network. This keeps the playable airport grounded in the
        repository's data instead of an invented identifier.
        """
        config = getattr(scenario, "infrastructure", None)
        if config is None:
            raise InfrastructureError(
                f"scenario {getattr(scenario, 'scenario_id', '<unknown>')!r} "
                "has no infrastructure configuration"
            )
        manager = cls.from_config(config, catalog)
        if network is not None and not _network_has_airport(network, manager.airport.code):
            raise InfrastructureError(
                f"airport {manager.airport.code!r} is not present in the validated network"
            )
        return manager

    @classmethod
    def from_dict(
        cls, data: dict, catalog: FacilityCatalog | None = None
    ) -> "AirportInfrastructure":
        catalog = catalog or FacilityCatalog.load()
        state = InfrastructureState.from_dict(data)
        return cls(catalog, state)

    def construct(self, facility_type: FacilityType, units: int = 1) -> ActionReceipt:
        receipt = apply_action(
            self._state,
            self._catalog,
            ConstructionAction(
                action_type=ActionType.CONSTRUCT,
                facility_type=facility_type,
                units=units,
            ),
        )
        self._state = receipt.state
        return receipt

    def upgrade(self, facility_id: str) -> ActionReceipt:
        receipt = apply_action(
            self._state,
            self._catalog,
            ConstructionAction(
                action_type=ActionType.UPGRADE,
                facility_id=facility_id,
            ),
        )
        self._state = receipt.state
        return receipt

    def accrue_operating_costs(self, minutes: int) -> float:
        """Charge operating cost for a simulation period and return the cost."""
        previous = self._state.economy.operating_cost_accrued
        self._state = self._state.accrue_operating_costs(minutes)
        return self._state.economy.operating_cost_accrued - previous

    def capacity(self, facility_type: FacilityType) -> int:
        return self._state.capacity(facility_type)

    def capacity_by_type(self) -> dict[FacilityType, int]:
        return self._state.capacity_by_type()

    def operating_cost_per_hour(self) -> float:
        return self._state.operating_cost_per_hour

    def to_dict(self) -> dict:
        return self._state.to_dict()


def _network_has_airport(network: "AirportNetwork", code: str) -> bool:
    return code in network.airports
