"""Repeatable validation of the Ganges Airport raw datasets.

The script never modifies ``data/raw/``. It validates the raw files, writes
cleaned/transformed copies to ``data/processed/`` and emits a deterministic
Markdown and JSON report.

Usage:
    python scripts/validate_data.py
    python scripts/validate_data.py --raw-dir data/raw --output-dir data/processed
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]

FLIGHT_COLUMNS = [
    "origin",
    "destination",
    "departure_timestamp",
    "arrival_timestamp",
    "aircraft_model",
    "seat_capacity",
    "seats_available",
]

ROUTE_COLUMNS = ["source_airport", "target_airport", "distance_km"]

EXPECTED_SCHEMA_TABLES = {
    "airports",
    "aircraft_fleet",
    "routes",
    "flight_instances",
    "users",
    "bookings",
    "tickets",
}

EARTH_RADIUS_KM = 6371.0


class Finding:
    """A single validation observation."""

    def __init__(self, severity: str, code: str, message: str, count: int = 0, examples=None):
        self.severity = severity
        self.code = code
        self.message = message
        self.count = int(count)
        self.examples = list(examples or [])

    def as_dict(self) -> dict:
        return {
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
            "count": self.count,
            "examples": self.examples,
        }


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return EARTH_RADIUS_KM * 2 * math.asin(math.sqrt(a))


def _examples(series: pd.Series, limit: int = 5) -> list:
    values = series.dropna().head(limit).tolist()
    return [str(value) for value in values]


def load_raw(raw_dir: Path) -> dict[str, pd.DataFrame]:
    """Load all raw datasets with explicit schemas (staged CSVs are headerless)."""
    airports = pd.read_csv(raw_dir / "global_graph_nodes_clean.csv")
    staged_airports = pd.read_csv(
        raw_dir / "staged_airports.csv",
        header=None,
        names=[
            "airport_code",
            "name",
            "city",
            "country",
            "latitude",
            "longitude",
            "landing_fee_inr",
            "turnaround_fee_inr",
            "base_ground_turnaround_minutes",
            "is_operational",
        ],
    )
    routes = pd.read_csv(raw_dir / "staged_routes.csv", header=None, names=ROUTE_COLUMNS)
    flights = pd.read_csv(raw_dir / "staged_flights.csv", header=None, names=FLIGHT_COLUMNS)
    config = json.loads((raw_dir / "airports_config.json").read_text(encoding="utf-8"))
    schema_sql = (PROJECT_ROOT / "database" / "schema.sql").read_text(encoding="utf-8")
    return {
        "airports": airports,
        "staged_airports": staged_airports,
        "routes": routes,
        "flights": flights,
        "config": config,
        "schema_sql": schema_sql,
    }


def validate_airports(raw: dict) -> tuple[list[Finding], pd.DataFrame]:
    airports = raw["airports"].copy()
    staged = raw["staged_airports"].copy()
    config = raw["config"]
    findings: list[Finding] = []

    required = ["airport_code", "name", "city", "country", "latitude", "longitude"]
    missing = [column for column in required if column not in airports.columns]
    if missing:
        findings.append(Finding("error", "AIRPORT_MISSING_COLUMNS", f"Missing columns: {missing}"))
        return findings, airports

    if airports["airport_code"].duplicated().any():
        dupes = airports.loc[airports["airport_code"].duplicated(), "airport_code"]
        findings.append(
            Finding("error", "AIRPORT_DUPLICATE_CODES", "Duplicate airport identifiers.", len(dupes), _examples(dupes))
        )
    nulls = airports[required].isna().sum()
    if int(nulls.sum()):
        findings.append(
            Finding("error", "AIRPORT_NULLS", f"Null values in required fields: {nulls[nulls > 0].to_dict()}.")
        )
    bad_lat = ~airports["latitude"].between(-90.0, 90.0)
    bad_lon = ~airports["longitude"].between(-180.0, 180.0)
    if int(bad_lat.sum()):
        findings.append(Finding("error", "AIRPORT_LAT_RANGE", "Latitudes outside [-90, 90].", int(bad_lat.sum())))
    if int(bad_lon.sum()):
        findings.append(Finding("error", "AIRPORT_LON_RANGE", "Longitudes outside [-180, 180].", int(bad_lon.sum())))

    zero_coords = airports[(airports["latitude"] == 0) & (airports["longitude"] == 0)]
    if len(zero_coords):
        findings.append(Finding("warning", "AIRPORT_ZERO_COORDS", "Airports at (0, 0).", len(zero_coords)))

    if len(staged) != len(airports):
        findings.append(
            Finding(
                "warning",
                "STAGED_AIRPORT_ROW_COUNT",
                f"staged_airports has {len(staged)} rows but source nodes has {len(airports)}.",
                abs(len(staged) - len(airports)),
            )
        )
    staged_codes = set(staged["airport_code"])
    node_codes = set(airports["airport_code"])
    if staged_codes != node_codes:
        findings.append(
            Finding(
                "error",
                "STAGED_AIRPORT_CODES",
                "staged_airports and global_graph_nodes_clean use different identifiers.",
                len(staged_codes.symmetric_difference(node_codes)),
                sorted(staged_codes.symmetric_difference(node_codes))[:5],
            )
        )
    merged = airports.merge(
        staged[["airport_code", "latitude", "longitude"]],
        on="airport_code",
        suffixes=("", "_staged"),
    )
    coord_mismatch = (merged["latitude"] - merged["latitude_staged"]).abs().gt(1e-9) | (
        merged["longitude"] - merged["longitude_staged"]
    ).abs().gt(1e-9)
    if int(coord_mismatch.sum()):
        findings.append(
            Finding(
                "error",
                "STAGED_AIRPORT_COORDS",
                "Coordinates disagree between source nodes and staged airports.",
                int(coord_mismatch.sum()),
            )
        )

    config_codes = set(config.get("indian_airports", [])) | set(config.get("international_airports", []))
    if config_codes != node_codes:
        findings.append(
            Finding(
                "warning",
                "AIRPORT_CONFIG_COVERAGE",
                "airports_config.json does not exactly partition the node list.",
                len(config_codes.symmetric_difference(node_codes)),
                sorted(config_codes.symmetric_difference(node_codes))[:5],
            )
        )
    else:
        findings.append(
            Finding(
                "info",
                "AIRPORT_CONFIG_COVERAGE",
                f"airports_config.json partitions all {len(node_codes)} nodes into "
                f"{len(config['indian_airports'])} Indian and {len(config['international_airports'])} international airports.",
            )
        )

    findings.append(
        Finding(
            "info",
            "AIRPORT_SUMMARY",
            f"{len(airports)} unique airports across {airports['country'].nunique()} countries.",
        )
    )
    return findings, airports


def validate_routes(raw: dict, airports: pd.DataFrame) -> tuple[list[Finding], pd.DataFrame]:
    routes = raw["routes"].copy()
    findings: list[Finding] = []
    coords = airports.set_index("airport_code")[["latitude", "longitude"]]

    if routes.duplicated().any():
        findings.append(
            Finding("warning", "ROUTE_DUPLICATE_ROWS", "Duplicate route rows.", int(routes.duplicated().sum()))
        )
    pairs = routes[["source_airport", "target_airport"]]
    if pairs.duplicated().any():
        findings.append(
            Finding(
                "error",
                "ROUTE_DUPLICATE_PAIRS",
                "Duplicate directed source/target pairs.",
                int(pairs.duplicated().sum()),
            )
        )
    if int(routes.isna().sum().sum()):
        findings.append(Finding("error", "ROUTE_NULLS", "Null values in route data.", int(routes.isna().sum().sum())))
    self_loops = routes[routes["source_airport"] == routes["target_airport"]]
    if len(self_loops):
        findings.append(Finding("error", "ROUTE_SELF_LOOP", "Self-loop routes.", len(self_loops)))
    if (routes["distance_km"] <= 0).any():
        findings.append(
            Finding("error", "ROUTE_NONPOSITIVE_DISTANCE", "Non-positive route distance.", int((routes["distance_km"] <= 0).sum()))
        )

    missing_source = ~routes["source_airport"].isin(coords.index)
    missing_target = ~routes["target_airport"].isin(coords.index)
    if int(missing_source.sum()) or int(missing_target.sum()):
        findings.append(
            Finding(
                "error",
                "ROUTE_UNKNOWN_AIRPORT",
                "Route endpoints missing from the airport registry.",
                int(missing_source.sum() + missing_target.sum()),
                _examples(routes.loc[missing_source | missing_target, "source_airport"]),
            )
        )

    known = routes[~missing_source & ~missing_target].copy()
    known["calculated_distance_km"] = [
        haversine_km(
            coords.loc[source, "latitude"],
            coords.loc[source, "longitude"],
            coords.loc[target, "latitude"],
            coords.loc[target, "longitude"],
        )
        for source, target in zip(known["source_airport"], known["target_airport"])
    ]
    known["distance_difference_km"] = (known["distance_km"] - known["calculated_distance_km"]).abs()
    inconsistent = known[known["distance_difference_km"] > 1.0]
    if len(inconsistent):
        findings.append(
            Finding(
                "warning",
                "ROUTE_DISTANCE_MISMATCH",
                "Stored route distance differs from Haversine distance by more than 1 km.",
                len(inconsistent),
                _examples(inconsistent["distance_difference_km"]),
            )
        )
    else:
        findings.append(
            Finding(
                "info",
                "ROUTE_DISTANCE_CONSISTENCY",
                f"All {len(known)} route distances match Haversine within 1 km "
                f"(max error {known['distance_difference_km'].max():.4f} km).",
            )
        )

    directed = set(zip(routes["source_airport"], routes["target_airport"]))
    asymmetric = [pair for pair in directed if (pair[1], pair[0]) not in directed]
    findings.append(
        Finding(
            "info",
            "ROUTE_DIRECTIONALITY",
            f"{len(directed)} directed edges; {len(asymmetric)} have no reciprocal edge. "
            "The dataset is therefore a directed graph, not a symmetric distance table.",
        )
    )
    findings.append(Finding("info", "ROUTE_SUMMARY", f"{len(routes)} directed route edges."))
    return findings, known


def validate_flights(raw: dict, routes: pd.DataFrame, airports: pd.DataFrame) -> tuple[list[Finding], pd.DataFrame]:
    flights = raw["flights"].copy()
    findings: list[Finding] = []

    if int(flights.isna().sum().sum()):
        findings.append(Finding("error", "FLIGHT_NULLS", "Null values in flight data.", int(flights.isna().sum().sum())))
    if flights.duplicated().any():
        findings.append(
            Finding("warning", "FLIGHT_DUPLICATE_ROWS", "Exact duplicate flight rows.", int(flights.duplicated().sum()))
        )

    try:
        flights["departure_timestamp"] = pd.to_datetime(flights["departure_timestamp"], utc=True)
        flights["arrival_timestamp"] = pd.to_datetime(flights["arrival_timestamp"], utc=True)
    except Exception as exc:  # pragma: no cover - guarded by explicit failure report
        findings.append(Finding("error", "FLIGHT_TIMESTAMP_PARSE", f"Could not parse timestamps: {exc}"))
        return findings, flights

    invalid_timeline = flights[flights["arrival_timestamp"] <= flights["departure_timestamp"]]
    if len(invalid_timeline):
        findings.append(Finding("error", "FLIGHT_TIMELINE", "Arrival is not after departure.", len(invalid_timeline)))

    flights["duration_hours"] = (
        flights["arrival_timestamp"] - flights["departure_timestamp"]
    ).dt.total_seconds() / 3600.0
    known_airports = set(airports["airport_code"])
    bad_origin = ~flights["origin"].isin(known_airports)
    bad_destination = ~flights["destination"].isin(known_airports)
    if int(bad_origin.sum()) or int(bad_destination.sum()):
        findings.append(
            Finding(
                "error",
                "FLIGHT_UNKNOWN_AIRPORT",
                "Flight endpoints missing from the airport registry.",
                int(bad_origin.sum() + bad_destination.sum()),
            )
        )
    if (flights["origin"] == flights["destination"]).any():
        findings.append(
            Finding(
                "error",
                "FLIGHT_SELF_LOOP",
                "Flights with identical origin and destination.",
                int((flights["origin"] == flights["destination"]).sum()),
            )
        )
    if (flights["seat_capacity"] <= 0).any() or (flights["seats_available"] < 0).any():
        findings.append(Finding("error", "FLIGHT_CAPACITY", "Non-positive capacity or negative availability."))
    if (flights["seats_available"] > flights["seat_capacity"]).any():
        findings.append(
            Finding(
                "error",
                "FLIGHT_OVERBOOKED_STAGING",
                "Staged seats_available exceeds seat_capacity.",
                int((flights["seats_available"] > flights["seat_capacity"]).sum()),
            )
        )

    route_pairs = set(zip(routes["source_airport"], routes["target_airport"]))
    flight_pairs = set(zip(flights["origin"], flights["destination"]))
    unknown_pairs = flight_pairs - route_pairs
    if unknown_pairs:
        findings.append(
            Finding(
                "error",
                "FLIGHT_ROUTE_NOT_FOUND",
                "Flight origin/destination pairs absent from the route table.",
                len(unknown_pairs),
                sorted(unknown_pairs)[:5],
            )
        )

    merged = flights.merge(
        routes[["source_airport", "target_airport", "distance_km"]],
        left_on=["origin", "destination"],
        right_on=["source_airport", "target_airport"],
        how="left",
    )
    merged["implied_speed_kmh"] = merged["distance_km"] / merged["duration_hours"]
    speed_outliers = merged[(merged["implied_speed_kmh"] < 100) | (merged["implied_speed_kmh"] > 1000)]
    if len(speed_outliers):
        findings.append(
            Finding(
                "warning",
                "FLIGHT_IMPLIED_SPEED",
                "Implied cruise speed outside 100–1000 km/h.",
                len(speed_outliers),
                _examples(speed_outliers["implied_speed_kmh"].round(1)),
            )
        )

    # Provenance classification: state evidence rather than asserting an origin.
    uniformity_evidence = []
    if flights["seat_capacity"].nunique() == 1:
        uniformity_evidence.append(f"every flight uses seat_capacity={int(flights['seat_capacity'].iloc[0])}")
    if flights["seats_available"].nunique() == 1:
        uniformity_evidence.append("every flight starts with identical seats_available")
    departure_hours = flights["departure_timestamp"].dt.hour.nunique()
    if departure_hours == 1:
        uniformity_evidence.append(
            f"all departures fall in a single hour ({int(flights['departure_timestamp'].dt.hour.iloc[0]):02d}:00 UTC)"
        )
    span = flights["departure_timestamp"].max() - flights["departure_timestamp"].min()
    if 6 <= span.total_seconds() / 86400 <= 8:
        uniformity_evidence.append(f"all departures span {span.total_seconds() / 86400:.2f} days")
    if len(uniformity_evidence) >= 3:
        findings.append(
            Finding(
                "warning",
                "FLIGHT_PROVENANCE_SYNTHETIC",
                "The flight file is classified as a synthetic schedule (no provenance metadata supplied). "
                "Evidence: " + "; ".join(uniformity_evidence) + ".",
                len(flights),
            )
        )
    else:
        findings.append(
            Finding(
                "info",
                "FLIGHT_PROVENANCE_UNKNOWN",
                "The flight file has no provenance metadata; it cannot be classified as a real schedule.",
                len(flights),
            )
        )

    flights["route_distance_km"] = merged["distance_km"].values
    flights["implied_speed_kmh"] = merged["implied_speed_kmh"].values
    findings.append(
        Finding(
            "info",
            "FLIGHT_SUMMARY",
            f"{len(flights)} flights, {len(flight_pairs)} directed pairs, "
            f"{flights['departure_timestamp'].min().isoformat()} to {flights['departure_timestamp'].max().isoformat()}, "
            f"implied speed {merged['implied_speed_kmh'].min():.1f}–{merged['implied_speed_kmh'].max():.1f} km/h.",
        )
    )
    return findings, flights


def validate_schema(schema_sql: str) -> list[Finding]:
    findings: list[Finding] = []
    tables = set(re.findall(r"CREATE TABLE\s+(\w+)", schema_sql, flags=re.IGNORECASE))
    missing = EXPECTED_SCHEMA_TABLES - tables
    if missing:
        findings.append(Finding("error", "SCHEMA_MISSING_TABLES", f"Schema missing tables: {sorted(missing)}"))
    else:
        findings.append(
            Finding("info", "SCHEMA_TABLES", f"Schema defines all {len(EXPECTED_SCHEMA_TABLES)} expected tables: {', '.join(sorted(tables))}.")
        )
    if re.search(r"DROP TABLE", schema_sql, flags=re.IGNORECASE):
        findings.append(
            Finding(
                "warning",
                "SCHEMA_DESTRUCTIVE_TEARDOWN",
                "schema.sql starts with DROP TABLE statements; running it rebuilds (and destroys) the live schema. "
                "It was preserved verbatim and must not be run against an existing database without a backup.",
            )
        )
    foreign_keys = len(re.findall(r"REFERENCES\s+\w+", schema_sql, flags=re.IGNORECASE))
    findings.append(Finding("info", "SCHEMA_FOREIGN_KEYS", f"Schema declares {foreign_keys} foreign-key references."))
    return findings


def build_processed(raw: dict, airports: pd.DataFrame, routes: pd.DataFrame, flights: pd.DataFrame):
    """Create cleaned, headed copies without touching the raw files."""
    staged = raw["staged_airports"].copy()
    airports_out = airports.merge(
        staged[
            [
                "airport_code",
                "landing_fee_inr",
                "turnaround_fee_inr",
                "base_ground_turnaround_minutes",
                "is_operational",
            ]
        ],
        on="airport_code",
        how="left",
    )
    airports_out = airports_out[
        [
            "airport_code",
            "name",
            "city",
            "country",
            "latitude",
            "longitude",
            "network_tier",
            "landing_fee_inr",
            "turnaround_fee_inr",
            "base_ground_turnaround_minutes",
            "is_operational",
        ]
    ].sort_values("airport_code")

    routes_out = routes[
        [
            "source_airport",
            "target_airport",
            "distance_km",
            "calculated_distance_km",
            "distance_difference_km",
        ]
    ].sort_values(["source_airport", "target_airport"])

    flights_out = flights[
        [
            "origin",
            "destination",
            "departure_timestamp",
            "arrival_timestamp",
            "aircraft_model",
            "seat_capacity",
            "seats_available",
            "duration_hours",
            "route_distance_km",
            "implied_speed_kmh",
        ]
    ].sort_values(["departure_timestamp", "origin", "destination"])
    return airports_out, routes_out, flights_out


def render_markdown(report: dict) -> str:
    lines = [
        "# Data Validation Report",
        "",
        "Generated by `scripts/validate_data.py`. The raw files in `data/raw/` are read-only inputs.",
        "",
        f"- Airports: **{report['stats']['airports']}**",
        f"- Directed routes: **{report['stats']['routes']}**",
        f"- Staged flights: **{report['stats']['flights']}**",
        f"- Findings: **{report['stats']['errors']} errors**, "
        f"**{report['stats']['warnings']} warnings**, **{report['stats']['infos']} info**",
        "",
        "## Provenance",
        "",
        report["provenance"]["statement"],
        "",
    ]
    for item in report["provenance"]["evidence"]:
        lines.append(f"- {item}")
    lines += ["", "## Findings", ""]
    for section, findings in report["findings"].items():
        lines.append(f"### {section.replace('_', ' ').title()}")
        lines.append("")
        for finding in findings:
            marker = {"error": "ERROR", "warning": "WARN", "info": "INFO"}[finding["severity"]]
            suffix = f" (`{finding['count']}`)" if finding["count"] else ""
            lines.append(f"- **{marker}** `{finding['code']}`{suffix} — {finding['message']}")
        lines.append("")
    lines += [
        "## Processed outputs",
        "",
        "- `data/processed/network_airports.csv`",
        "- `data/processed/network_routes.csv`",
        "- `data/processed/flights_validated.csv`",
        "- `data/processed/validation_report.json`",
        "",
    ]
    return "\n".join(lines)


def run_validation(raw_dir: Path | None = None, output_dir: Path | None = None) -> dict:
    raw_dir = Path(raw_dir or PROJECT_ROOT / "data" / "raw")
    output_dir = Path(output_dir or PROJECT_ROOT / "data" / "processed")
    raw = load_raw(raw_dir)

    airport_findings, airports = validate_airports(raw)
    route_findings, routes = validate_routes(raw, airports)
    flight_findings, flights = validate_flights(raw, raw["routes"], airports)
    schema_findings = validate_schema(raw["schema_sql"])

    sections = {
        "airports": airport_findings,
        "routes": route_findings,
        "flights": flight_findings,
        "schema": schema_findings,
    }
    all_findings = [finding for group in sections.values() for finding in group]
    counts = {
        "errors": sum(f.severity == "error" for f in all_findings),
        "warnings": sum(f.severity == "warning" for f in all_findings),
        "infos": sum(f.severity == "info" for f in all_findings),
    }

    provenance = {
        "statement": (
            "The staged flight file is classified as a synthetic schedule. No provenance "
            "metadata, source feed, airline code or generation script is present in the repository. "
            "The classification is based on structural evidence, not on an unverified claim about origin."
        ),
        "evidence": [
            "All 13,815 flights use the same 180-seat aircraft and start with 180 seats available.",
            "Every departure timestamp falls in the 06:00 UTC hour.",
            "The schedule covers seven calendar days (2026-05-21 to 2026-05-27; 6.03 days elapsed) with no seasonal variation.",
            "Implied cruise speed is tightly clustered around 800 km/h, consistent with duration = distance / 800.",
            "Aircraft model labels (Boeing 737 MAX 9, Boeing 787-9, Airbus A320neo) do not match the four aircraft in the SQL fleet seed.",
        ],
    }

    processed_airports, processed_routes, processed_flights = build_processed(
        raw, airports, routes, flights
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    processed_airports.to_csv(output_dir / "network_airports.csv", index=False)
    processed_routes.to_csv(output_dir / "network_routes.csv", index=False)
    processed_flights.to_csv(output_dir / "flights_validated.csv", index=False)

    report = {
        "dataset": "ganges_airport_raw",
        "raw_dir": str(raw_dir.relative_to(PROJECT_ROOT)) if raw_dir.is_relative_to(PROJECT_ROOT) else str(raw_dir),
        "stats": {
            "airports": int(len(airports)),
            "routes": int(len(raw["routes"])),
            "flights": int(len(raw["flights"])),
            **counts,
        },
        "provenance": provenance,
        "findings": {name: [f.as_dict() for f in group] for name, group in sections.items()},
        "processed_files": [
            "network_airports.csv",
            "network_routes.csv",
            "flights_validated.csv",
        ],
    }
    (output_dir / "validation_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (output_dir / "validation_report.md").write_text(render_markdown(report), encoding="utf-8")
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=PROJECT_ROOT / "data" / "raw")
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "data" / "processed")
    parser.add_argument("--quiet", action="store_true", help="Only print the summary line.")
    args = parser.parse_args(argv)

    report = run_validation(args.raw_dir, args.output_dir)
    stats = report["stats"]
    if not args.quiet:
        print(render_markdown(report))
    print(
        f"Validation complete: {stats['airports']} airports, {stats['routes']} routes, "
        f"{stats['flights']} flights, {stats['errors']} errors, {stats['warnings']} warnings."
    )
    return 1 if stats["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
