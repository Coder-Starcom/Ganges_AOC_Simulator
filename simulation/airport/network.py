"""Validated airport/route network with no database or frontend dependency."""

from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class NetworkError(ValueError):
    """Raised when network data is missing or internally inconsistent."""


@dataclass(frozen=True, slots=True)
class Airport:
    code: str
    name: str
    city: str
    country: str
    latitude: float
    longitude: float
    network_tier: str = ""

    def __post_init__(self):
        if not self.code or not self.code.isupper():
            raise NetworkError(f"invalid airport code: {self.code!r}")
        if not -90.0 <= self.latitude <= 90.0:
            raise NetworkError(f"invalid latitude for {self.code}: {self.latitude}")
        if not -180.0 <= self.longitude <= 180.0:
            raise NetworkError(f"invalid longitude for {self.code}: {self.longitude}")


@dataclass(frozen=True, slots=True)
class Route:
    origin: str
    destination: str
    distance_km: float

    def __post_init__(self):
        if not self.origin or not self.destination:
            raise NetworkError("route endpoints must not be empty")
        if self.origin == self.destination:
            raise NetworkError(f"self-loop route: {self.origin}")
        if not self.distance_km > 0:
            raise NetworkError(f"non-positive distance for {self.origin}->{self.destination}")


@dataclass(frozen=True, slots=True)
class NetworkPath:
    """A contiguous one- or two-leg path through the network."""

    legs: tuple[Route, ...]

    def __post_init__(self):
        if not self.legs:
            raise NetworkError("a path must contain at least one leg")
        for first, second in zip(self.legs, self.legs[1:]):
            if first.destination != second.origin:
                raise NetworkError("path legs are not contiguous")

    @property
    def origin(self) -> str:
        return self.legs[0].origin

    @property
    def destination(self) -> str:
        return self.legs[-1].destination

    @property
    def connections(self) -> int:
        return len(self.legs) - 1

    @property
    def total_distance_km(self) -> float:
        return round(sum(leg.distance_km for leg in self.legs), 2)

    def airport_codes(self) -> tuple[str, ...]:
        return (self.origin,) + tuple(leg.destination for leg in self.legs)


class AirportNetwork:
    """Directed airport graph loaded from validated processed data."""

    def __init__(self, airports: dict[str, Airport], routes: dict[tuple[str, str], Route]):
        if not airports:
            raise NetworkError("network must contain at least one airport")
        self._airports = dict(airports)
        self._routes = dict(routes)
        self._outgoing: dict[str, dict[str, Route]] = defaultdict(dict)
        for (origin, destination), route in self._routes.items():
            if origin not in self._airports or destination not in self._airports:
                raise NetworkError(f"route references unknown airport: {origin}->{destination}")
            self._outgoing[origin][destination] = route

    @property
    def airports(self) -> dict[str, Airport]:
        return dict(self._airports)

    @property
    def routes(self) -> dict[tuple[str, str], Route]:
        return dict(self._routes)

    def airport(self, code: str) -> Airport:
        try:
            return self._airports[code]
        except KeyError as exc:
            raise NetworkError(f"unknown airport: {code}") from exc

    def route(self, origin: str, destination: str) -> Route | None:
        return self._routes.get((origin, destination))

    def has_route(self, origin: str, destination: str) -> bool:
        return (origin, destination) in self._routes

    def outgoing(self, origin: str) -> tuple[str, ...]:
        return tuple(sorted(self._outgoing.get(origin, {})))

    def direct_path(self, origin: str, destination: str) -> NetworkPath | None:
        route = self.route(origin, destination)
        return NetworkPath((route,)) if route else None

    def find_connection(self, origin: str, destination: str) -> NetworkPath | None:
        """Return the shortest one-stop path, or ``None`` if none exists.

        Ties are broken by hub code so the choice is deterministic.
        """
        if origin not in self._airports or destination not in self._airports:
            return None
        candidates: list[tuple[float, str, Route, Route]] = []
        for hub, first in self._outgoing.get(origin, {}).items():
            if hub == destination:
                continue
            second = self._routes.get((hub, destination))
            if second is None:
                continue
            candidates.append((first.distance_km + second.distance_km, hub, first, second))
        if not candidates:
            return None
        _, _, first, second = min(candidates, key=lambda item: (item[0], item[1]))
        return NetworkPath((first, second))

    @classmethod
    def load(cls, processed_dir: Path | None = None) -> "AirportNetwork":
        """Load processed network files, falling back to validated raw inputs."""
        processed_dir = Path(processed_dir or PROJECT_ROOT / "data" / "processed")
        airports_path = processed_dir / "network_airports.csv"
        routes_path = processed_dir / "network_routes.csv"
        if airports_path.is_file() and routes_path.is_file():
            return cls._from_processed(airports_path, routes_path)

        raw_dir = PROJECT_ROOT / "data" / "raw"
        return cls._from_raw(raw_dir / "global_graph_nodes_clean.csv", raw_dir / "staged_routes.csv")

    @classmethod
    def _from_processed(cls, airports_path: Path, routes_path: Path) -> "AirportNetwork":
        airports: dict[str, Airport] = {}
        with airports_path.open("r", encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                airport = Airport(
                    code=row["airport_code"],
                    name=row["name"],
                    city=row["city"],
                    country=row["country"],
                    latitude=float(row["latitude"]),
                    longitude=float(row["longitude"]),
                    network_tier=row.get("network_tier", ""),
                )
                if airport.code in airports:
                    raise NetworkError(f"duplicate airport code: {airport.code}")
                airports[airport.code] = airport

        routes: dict[tuple[str, str], Route] = {}
        with routes_path.open("r", encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                route = Route(
                    origin=row["source_airport"],
                    destination=row["target_airport"],
                    distance_km=float(row["distance_km"]),
                )
                routes[(route.origin, route.destination)] = route
        return cls(airports, routes)

    @classmethod
    def _from_raw(cls, airports_path: Path, routes_path: Path) -> "AirportNetwork":
        if not airports_path.is_file() or not routes_path.is_file():
            raise NetworkError(
                "network data not found; run `python scripts/validate_data.py` first"
            )
        airports: dict[str, Airport] = {}
        with airports_path.open("r", encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                airport = Airport(
                    code=row["airport_code"],
                    name=row["name"],
                    city=row["city"],
                    country=row["country"],
                    latitude=float(row["latitude"]),
                    longitude=float(row["longitude"]),
                    network_tier=row.get("network_tier", ""),
                )
                airports[airport.code] = airport
        routes: dict[tuple[str, str], Route] = {}
        with routes_path.open("r", encoding="utf-8", newline="") as handle:
            for row in csv.reader(handle):
                if not row:
                    continue
                route = Route(origin=row[0], destination=row[1], distance_km=float(row[2]))
                routes[(route.origin, route.destination)] = route
        return cls(airports, routes)
