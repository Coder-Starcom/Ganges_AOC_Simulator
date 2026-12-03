# Data Dictionary

## Raw datasets (`data/raw/`, immutable)

Raw files are preserved byte-for-byte. They are never overwritten by scripts.

### `global_graph_nodes_clean.csv` (150 rows, header row)

| Column | Type | Notes |
|---|---|---|
| `airport_code` | text (IATA) | Primary identifier; unique; all 150 also appear in `airports_config.json`. |
| `name` | text | Airport name. |
| `city` | text | Served city. |
| `country` | text | ISO-2 country code. |
| `latitude` | float | Decimal degrees; validated to [-90, 90]. |
| `longitude` | float | Decimal degrees; validated to [-180, 180]. |
| `network_tier` | text | Narrative classification (e.g. `Premium Global Hub`); not used by the simulator. |

### `airports_config.json`

Reference partition of the 150 nodes into `indian_airports` (50) and
`international_airports` (100). It contains identifiers only, not coordinates or demand.

### `staged_airports.csv` (150 rows, **no header**)

Column order: `airport_code, name, city, country, latitude, longitude,
landing_fee_inr, turnaround_fee_inr, base_ground_turnaround_minutes, is_operational`.

The fee and turnaround values are defaults applied by the legacy seeding script, not
airport-specific real tariffs.

### `staged_routes.csv` (3,276 rows, **no header**)

Column order: `source_airport, target_airport, distance_km`.

Every directed edge has a reciprocal edge. Distances match Haversine great-circle
distance within 0.005 km. The route set was randomly thinned by the legacy `add_routes.py`
generator; it is a synthetic network, not a published route map.

### `staged_flights.csv` (13,815 rows, **no header**)

Column order: `origin, destination, departure_timestamp, arrival_timestamp,
aircraft_model, seat_capacity, seats_available`.

- Timestamps are ISO-8601 with `+00:00` (UTC).
- `seat_capacity` and `seats_available` are both 180 in every row.
- The file is classified as a **synthetic schedule**; see
  [`DATA_VALIDATION.md`](DATA_VALIDATION.md).
- It is a reference schedule for later flight-operations milestones. Milestone 2 does
  not treat these flights as confirmed bookings.

### `database/schema.sql`

PostgreSQL DDL for seven tables. It starts with `DROP TABLE` statements and is intended
for a controlled rebuild, not for migrating a live database.

## Processed datasets (`data/processed/`)

Produced by `python scripts/validate_data.py`; safe to regenerate.

| File | Granularity | Key columns |
|---|---|---|
| `network_airports.csv` | one row per airport | `airport_code, name, city, country, latitude, longitude, network_tier, landing_fee_inr, turnaround_fee_inr, base_ground_turnaround_minutes, is_operational` |
| `network_routes.csv` | one row per directed edge | `source_airport, target_airport, distance_km, calculated_distance_km, distance_difference_km` |
| `flights_validated.csv` | one row per staged flight | `origin, destination, departure_timestamp, arrival_timestamp, aircraft_model, seat_capacity, seats_available, duration_hours, route_distance_km, implied_speed_kmh` |
| `validation_report.json` | findings | deterministic machine-readable report |
| `validation_report.md` | findings | human-readable version |

The simulator loads `network_airports.csv` and `network_routes.csv` only.

## Scenario files (`data/scenarios/*.json`)

A scenario is a validated JSON object. All values are synthetic and illustrative; they
are **not** observed passenger counts.

| Field | Type | Meaning |
|---|---|---|
| `scenario_id` | string | Stable identifier used in output paths. |
| `name` | string | Human label. |
| `description` | string | Assumptions and intent. |
| `simulation.start_time` | ISO-8601 with timezone | Simulation clock start. |
| `simulation.duration_hours` | positive int | Total simulated duration. |
| `simulation.time_step_minutes` | positive int | Tick size; must divide the duration exactly. |
| `random_seed` | int | Base seed for independent RNG streams. |
| `demand_intensity` | positive float | Global multiplier on every route rate. |
| `willingness_to_pay_scale` | positive float | Multiplier on category WTP distributions. |
| `price_sensitivity_scale` | positive float | Multiplier on category price sensitivity. |
| `routes` | array | `{origin, destination, base_daily_rate}`; rate is synthetic requests/day per route. |
| `category_proportions` | object | Shares for `leisure`, `business`, `early_booker`, `late_booker`, `connecting`; must sum to 1. |
| `time_of_day_multipliers` | 24 positive floats | Intraday shape. The generator normalises it to mean 1.0, so it changes timing without changing total daily demand. |
| `day_of_week_multipliers` | 7 positive floats | Monday→Sunday shape, normalised to mean 1.0 by the generator. |
| `lead_time_multipliers` | object | Bucket → relative weight for time remaining before departure. Buckets: `0-1d`, `1-3d`, `3-7d`, `7-14d`, `14-30d`, `30+d`. |
| `infrastructure` | object or absent | Optional Milestone 3 airport configuration. Absent means the scenario is demand-only. See below. |
| `flow` | object or absent | Optional Milestone 4 passenger-processing configuration. Absent means the scenario cannot be run through the flow engine. See below. |
| `flights` | object or absent | Optional Milestone 5 synthetic flight schedule. Absent means the scenario cannot be run through flight operations. See below. |

### Scenario `infrastructure` block

| Field | Type | Meaning |
|---|---|---|
| `airport.code` | 3 uppercase letters | Playable airport; must exist in the validated network when the infrastructure is loaded with a network. |
| `airport.name` | string | Display name; should match the validated network name. |
| `starting_capital_inr` | non-negative float | Cash available for construction and operating costs. |
| `operating_cost_period_hours` | positive int | Period used for the demo's operating-cost estimate; it does not accrue automatically. |
| `initial_facilities` | non-empty array | `{facility_type, units}` groups that exist at scenario start; each type may appear once. |

### Scenario `flow` block

| Field | Type | Meaning |
|---|---|---|
| `arrivals.mode` | enum | `request_time` (only supported adapter). |
| `arrivals.offset_mean_minutes` | float | Mean offset from the demand request's booking time; must lie inside the bounds. |
| `arrivals.offset_sd_minutes` | non-negative float | Standard deviation of the offset. |
| `arrivals.offset_min_minutes` / `offset_max_minutes` | float | Clipping bounds; min must be below max. |
| `service_times` | object | Per facility type (`check_in_counter`, `security_lane`) service variability. Means are derived from M3 capacity. |
| `service_times.*.distribution` | enum | `deterministic` or `lognormal`. |
| `service_times.*.coefficient_of_variation` | non-negative float | Must be 0 for deterministic and > 0 for lognormal. |
| `check_in_probability` | float [0, 1] | Probability an admitted passenger requires check-in; one draw is consumed per admitted passenger. |
| `check_in_if_baggage` | bool | Force check-in for passengers with baggage. |
| `security_required` | bool | Whether security is a required stage. |
| `waiting_area_required` | bool | When false, passengers complete without occupying post-security storage. |

### Scenario `flights` block

| Field | Type | Meaning |
|---|---|---|
| `boarding_lead_minutes` | positive int | Boarding starts this many minutes before departure. |
| `boarding_close_minutes` | int | Boarding closes this many minutes before departure; must be non-negative and below the lead. |
| `gate_occupancy_before_minutes` | non-negative int | Gate interval starts this many minutes before departure. |
| `gate_occupancy_after_minutes` | non-negative int | Gate interval ends this many minutes after departure. |
| `flights` | non-empty array | Synthetic schedule. See below. |
| `flights[].flight_id` | string | Stable ID such as `GA101`; unique. |
| `flights[].origin` / `destination` | 3 uppercase letters | Airport codes; origin and destination must differ. |
| `flights[].scheduled_departure` | ISO-8601 with timezone | Simulation-time departure. |
| `flights[].seat_capacity` | positive int | Seats offered. |

Derived at load time: `boarding_start`, `boarding_close`. All boarding windows and
departures must lie inside the scenario's simulation window.

## Flight-operations output (`data/processed/flight_runs/<scenario>_seed<seed>/`)

Generated artefacts, gitignored.

| File | Contents |
|---|---|
| `flight_summary.json` | Schedule/gate config, gate allocations and utilisation, per-flight eligible/boarded/load outcomes, passenger outcome counts, end-to-end counts, costs and flow/boarding fingerprints. |
| `flight_passengers.csv` | One row per admitted passenger: destination, outcome reason, flight ID, post-security and boarding timestamps. |
| `flights.csv` | Per-flight destination, times, gate, status, eligible, boarded, load factor, processing-at-close and boarding completion. |
| `gate_allocations.csv` | Gate occupancy intervals per allocated flight. |
| `flight_config.json` | Resolved scenario (including schedule), seed and fingerprints. |

Metric definitions are in [`FLIGHT_OPERATIONS.md`](FLIGHT_OPERATIONS.md).

## Passenger-flow output (`data/processed/flow_runs/<scenario>_seed<seed>/`)

Generated artefacts, gitignored.

| File | Contents |
|---|---|
| `flow_summary.json` | Arrival counts, stage counts, waiting-time statistics, facility utilisation, queue statistics, waiting-area blocking, M3 costs, flow configuration and a SHA-256 flow fingerprint. |
| `flow_passengers.csv` | One row per admitted passenger: arrival time, check-in/security queue and service timestamps, channel IDs, waits, waiting-area entry, blocking minutes and final state. |
| `flow_config.json` | Resolved scenario configuration, resolved seed, flow fingerprint and M2 passenger fingerprint. |

Metric definitions are in [`PASSENGER_FLOW.md`](PASSENGER_FLOW.md).

## Facility catalogue (`data/config/facility_catalog.json`)

Validated synthetic assumptions for every facility type. Unknown or missing keys are
rejected. All money is INR.

| Field | Type | Meaning |
|---|---|---|
| `catalog_version` | positive int | Catalogue schema version. |
| `currency` | string | Currency of all costs. |
| `note` | string | Human-readable provenance note; informational only. |
| `facility_types` | object | Keyed by `check_in_counter`, `security_lane`, `gate`, `waiting_area`. |
| `facility_types.*.display_name` | string | Human label. |
| `facility_types.*.description` | string | What the facility does. |
| `facility_types.*.capacity_kind` | enum | `throughput`, `storage` or `concurrent`; capacity kinds are not interchangeable. |
| `facility_types.*.capacity_unit` | string | `passengers_per_hour`, `persons` or `aircraft_stands`. |
| `facility_types.*.capacity_per_unit` | positive int | Capacity added by one unit, in `capacity_unit`. |
| `facility_types.*.construction_cost_per_unit` | non-negative float | Capital expenditure to build one unit. |
| `facility_types.*.operating_cost_per_hour_per_unit` | non-negative float | Recurring cost per operational unit per simulated hour. |
| `facility_types.*.max_units` | int ≥ 1 | Maximum number of units that may exist. |
| `facility_types.*.upgrade_supported` | bool | Whether an existing unit can be expanded. |
| `facility_types.*.upgrade_capacity_step` | int | Capacity added per upgrade; 0 when unsupported. |
| `facility_types.*.max_capacity_per_unit` | int | Capacity ceiling for one unit. |
| `facility_types.*.upgrade_cost` | non-negative float | Capital expenditure per upgrade; 0 when unsupported. |
| `facility_types.*.prerequisite` | facility type or null | Facility type that must already exist. |

## Infrastructure state JSON

Produced by `InfrastructureState.to_dict()` / `AirportInfrastructure.to_dict()`, for
example from `python scripts/demo_infrastructure.py --json`.

| Field | Type | Meaning |
|---|---|---|
| `airport` | object | `{code, name}`. |
| `economy.currency` | string | Currency. |
| `economy.starting_capital` | float | Starting cash. |
| `economy.capital_spent` | float | Sum of accepted construction/upgrade cost. |
| `economy.operating_cost_accrued` | float | Sum of operating cost charged for explicit periods. |
| `economy.operating_minutes` | int | Simulated minutes charged so far. |
| `economy.available_budget` | float | Derived: starting capital − capital spent − operating cost accrued. |
| `facilities` | array | One record per unit, ordered by facility type then ID. |
| `facilities[].facility_id` | string | Stable ID such as `CHK-01` or `WAIT-01`. |
| `facilities[].facility_type` | enum | Facility type. |
| `facilities[].capacity` | positive int | Capacity in the type's declared unit. |
| `facilities[].operating_cost_per_hour` | float | Operating cost of this unit per hour. |
| `facilities[].status` | enum | `operational` or `under_construction` (the latter is not produced yet). |
| `facilities[].upgrade_level` | int | Number of upgrades applied. |
| `capacity_by_type` | object | Derived total operational capacity per type. |
| `operating_cost_per_hour` | float | Derived hourly cost of operational facilities. |

## Simulation output (`data/processed/scenario_runs/<scenario>_seed<seed>/`)

| File | Contents |
|---|---|
| `passengers.csv` | One row per passenger demand request: ID, route, travel date, preferred departure, category, WTP, booking time, baggage, connection preference, status, price sensitivity, schedule flexibility, lead time, itinerary, unserved reason and generation metadata. |
| `summary.json` | Run config, totals, demand by route/category/interval/travel date, WTP and lead-time statistics, connection counts, unserved reasons and a SHA-256 passenger fingerprint. |
| `demand_by_route.csv` | Requests and unserved count per origin→destination. |
| `demand_by_category.csv` | Requests, share, unserved count, mean WTP and mean lead time per category. |
| `demand_by_interval.csv` | Requests per simulation tick (including zero-demand ticks). |
| `demand_by_travel_date.csv` | Requests per requested travel date. |
| `willingness_to_pay_by_category.csv` | WTP min/max/mean/median/quartiles per category. |
| `run_config.json` | Exact resolved scenario configuration, resolved seed and passenger fingerprint. |

## Flight data (`data/raw/staged_flights.csv`)

The staged timetable is synthetic (see [`DATA_VALIDATION.md`](DATA_VALIDATION.md)) and is
not used by the demand, infrastructure or flow milestones. Milestone 5 documents its own
explicit schedule source.

## Database schema (`database/schema.sql`)

| Table | Purpose | Key relationships |
|---|---|---|
| `airports` | Network nodes, coordinates, fees, turnaround time. | PK `airport_code`. |
| `aircraft_fleet` | Aircraft capacity and operating cost parameters. | PK `aircraft_id`. |
| `routes` | Directed route edges and distance. | FKs to `airports`; unique `(source_airport, target_airport)`. |
| `flight_instances` | Dated flight instances and remaining seat liquidity. | FKs to `routes`, `aircraft_fleet`; check constraints on timeline and non-negative seats. |
| `users` | Legacy synthetic booking profiles. | PK `user_id`. |
| `bookings` | Legacy booking header and simulated fuel multiplier. | FK to `users`. |
| `tickets` | Legacy ticket ledger with unique flight/seat pair. | FKs to `bookings`, `flight_instances`. |

The transactional booking schema is retained for Milestone 1 compatibility. It is not
used by the new demand generator and is not modified by validation.
