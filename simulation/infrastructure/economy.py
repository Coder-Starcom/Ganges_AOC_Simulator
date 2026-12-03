"""Capital and operating-cost accounting for the airport.

The model is deliberately small and deterministic:

* ``starting_capital`` is the cash available at scenario start.
* Capital expenditure is deducted immediately when an action succeeds.
* Operating cost is *accrued* for an explicit number of simulation minutes; it
  is never inferred from wall-clock time.
* Capital expenditure and operating cost are tracked in separate fields, so a
  report can never confuse one with the other.

Construction itself is instantaneous in Milestone 3, so no construction time is
charged.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from simulation.infrastructure.facilities import InfrastructureError


@dataclass(frozen=True, slots=True)
class Economy:
    """Cash position of the airport infrastructure."""

    currency: str
    starting_capital: float
    capital_spent: float = 0.0
    operating_cost_accrued: float = 0.0
    operating_minutes: int = 0

    def __post_init__(self):
        if not isinstance(self.currency, str) or not self.currency.strip():
            raise InfrastructureError("currency must be a non-empty string")
        for field_name in (
            "starting_capital",
            "capital_spent",
            "operating_cost_accrued",
        ):
            value = getattr(self, field_name)
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                raise InfrastructureError(f"{field_name} must be numeric")
            if not math.isfinite(value) or value < 0:
                raise InfrastructureError(
                    f"{field_name} must be finite and non-negative"
                )
        if (
            isinstance(self.operating_minutes, bool)
            or not isinstance(self.operating_minutes, int)
            or self.operating_minutes < 0
        ):
            raise InfrastructureError("operating_minutes must be a non-negative integer")

    @property
    def total_spent(self) -> float:
        return self.capital_spent + self.operating_cost_accrued

    @property
    def available_budget(self) -> float:
        """Cash left for further construction and upgrades.

        This may become negative if operating costs are accrued beyond the
        remaining cash; construction and upgrades are refused while it is
        below the required capital cost.
        """
        return self.starting_capital - self.total_spent

    def with_capital_expenditure(self, amount: float) -> "Economy":
        if not math.isfinite(amount) or amount < 0:
            raise InfrastructureError("capital expenditure must be finite and non-negative")
        return Economy(
            currency=self.currency,
            starting_capital=self.starting_capital,
            capital_spent=self.capital_spent + amount,
            operating_cost_accrued=self.operating_cost_accrued,
            operating_minutes=self.operating_minutes,
        )

    def with_operating_cost(self, amount: float, minutes: int) -> "Economy":
        if not math.isfinite(amount) or amount < 0:
            raise InfrastructureError("operating cost must be finite and non-negative")
        if isinstance(minutes, bool) or not isinstance(minutes, int) or minutes <= 0:
            raise InfrastructureError("operating minutes must be a positive integer")
        return Economy(
            currency=self.currency,
            starting_capital=self.starting_capital,
            capital_spent=self.capital_spent,
            operating_cost_accrued=self.operating_cost_accrued + amount,
            operating_minutes=self.operating_minutes + minutes,
        )

    def to_dict(self) -> dict:
        return {
            "currency": self.currency,
            "starting_capital": float(self.starting_capital),
            "capital_spent": float(self.capital_spent),
            "operating_cost_accrued": float(self.operating_cost_accrued),
            "operating_minutes": self.operating_minutes,
            "available_budget": float(self.available_budget),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Economy":
        if not isinstance(data, dict):
            raise InfrastructureError("economy must be a JSON object")
        allowed = {
            "currency",
            "starting_capital",
            "capital_spent",
            "operating_cost_accrued",
            "operating_minutes",
            "available_budget",
        }
        unknown = set(data) - allowed
        if unknown:
            raise InfrastructureError(f"unknown economy keys: {sorted(unknown)}")
        try:
            return cls(
                currency=data["currency"],
                starting_capital=data["starting_capital"],
                capital_spent=data.get("capital_spent", 0.0),
                operating_cost_accrued=data.get("operating_cost_accrued", 0.0),
                operating_minutes=data.get("operating_minutes", 0),
            )
        except KeyError as exc:
            raise InfrastructureError(f"missing economy key: {exc}") from exc
