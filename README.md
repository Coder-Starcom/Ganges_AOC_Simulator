# Ganges Airport — Build, Operate & Optimise

An airport management game and a mathematically grounded simulation/optimisation
research framework. The long-term question is:

> How can airports allocate infrastructure resources to handle changing passenger
> demand while controlling operating costs and passenger waiting times?

The project is built in nine milestones. **Milestones 1–5 are complete**: the repository
is restructured and validated; a deterministic passenger-demand engine runs on a
configurable clock; a single airport has a typed facility inventory with validated
construction/upgrade actions and capital/operating costs; passengers flow through finite
check-in and security capacity into a bounded post-security area; and scheduled flights
receive deterministic gate allocations and board passengers with explicit outcomes.
Milestone 6 (interactive game) has not started.

## Repository layout

```text
GANGES_AIRPORT/
├── app.py                     # Streamlit entrypoint (retained AOC dashboard)
├── README.md
├── progress.md                # canonical progress log
├── requirements.txt
├── Cost.md                    # legacy unit-economics reference
├── data/
│   ├── raw/                   # immutable original datasets
│   ├── processed/             # headed/validated copies + validation reports
│   ├── scenarios/             # reproducible scenario configuration
│   └── config/                # facility catalogue (capacities, costs, limits)
├── simulation/                # database- and frontend-independent simulation core
│   ├── core/                  # clock, event ordering, random streams
│   ├── passengers/            # passenger models, categories, demand generation
│   ├── airport/               # validated airport/route network
│   ├── infrastructure/        # facilities, construction transactions, economy
│   ├── operations/            # arrivals, queues, service, flow metrics
│   └── flights/               # schedule, gate allocation, boarding
├── scripts/                   # validation, scenario and infrastructure CLIs
├── database/                  # PostgreSQL schema, config, migrations
├── legacy/aoc/                # retained airline booking/pathfinding dashboard
├── research/                  # EDA, database inspection, experiment workspace
├── tests/
│   ├── simulation/
│   ├── infrastructure/
│   ├── operations/
│   ├── flights/
│   └── integration/
└── docs/                      # architecture, data dictionary, validation, migration
```

`optimisation/`, `frontend/` and the remaining research folders are reserved for later
milestones and are intentionally not filled with placeholder code.

## Quickstart

Requirements: Python 3.10+ (tested on 3.12.9) and, for the retained dashboard, a
PostgreSQL database.

```bash
python -m pip install -r requirements.txt
cp .env.example .env            # create this locally; never commit .env
```

`.env` must contain (only needed for the legacy dashboard/database tools):

```text
DATABASE_URL="postgresql://user:password@host/dbname?sslmode=require"
```

### Validate the data

```bash
python scripts/validate_data.py
```

This reads `data/raw/` without modifying it and writes cleaned files plus
`data/processed/validation_report.md` and `.json`.

### Run the passenger-demand simulator

```bash
python scripts/run_scenario.py --scenario data/scenarios/low_demand.json
python scripts/run_scenario.py --scenario data/scenarios/normal_demand.json
python scripts/run_scenario.py --scenario data/scenarios/peak_demand.json
```

Each run writes `passengers.csv`, `summary.json`, `run_config.json` and grouped demand
CSV files under `data/processed/scenario_runs/`. A run is reproducible from its scenario
plus seed.

Check reproducibility explicitly:

```bash
python scripts/reproducibility_experiment.py --scenario data/scenarios/normal_demand.json
```

Demand requests are deliberately **not** bookings. The demand engine stops at the
request/candidate-itinerary stage. Boarding, gates and optimisation are later milestones.

### Run the passenger-flow scenarios

```bash
python scripts/run_flow.py --scenario data/scenarios/flow_constrained.json
python scripts/run_flow.py --scenario data/scenarios/flow_expanded.json
python scripts/run_flow.py --scenario data/scenarios/flow_stress.json
python scripts/run_flow.py --scenario data/scenarios/flow_area_blocked.json
```

Each run writes `flow_summary.json`, `flow_passengers.csv` and `flow_config.json` under
`data/processed/flow_runs/`. `flow_constrained` and `flow_expanded` use the same demand
realisation and seed; only infrastructure capacity differs. Arrival times and service
times are explicit synthetic assumptions, not a real timetable.

### Run the flight and boarding scenarios

```bash
python scripts/run_flights.py --scenario data/scenarios/flight_normal.json
python scripts/run_flights.py --scenario data/scenarios/flight_gate_constrained.json
python scripts/run_flights.py --scenario data/scenarios/flight_bottleneck.json
python scripts/run_flights.py --scenario data/scenarios/flight_overbooked.json
python scripts/run_flights.py --scenario data/scenarios/flight_unmatched.json
```

These run the M4 flow and then apply a synthetic flight schedule, deterministic gate
allocation and boarding. Outputs (`flight_summary.json`, `flight_passengers.csv`,
`flights.csv`, `gate_allocations.csv`) are written under `data/processed/flight_runs/`.
The schedule is explicit synthetic scenario data; the repository's staged flight file is
synthetic and is not used.

### Inspect the airport infrastructure

```bash
python scripts/demo_infrastructure.py
python scripts/demo_infrastructure.py --construct security_lane:1 --upgrade CHK-01
python scripts/demo_infrastructure.py --json
```

This builds the starting airport from `normal_demand.json`, applies a validated
construction action, and prints the resulting capacity, capital cost, remaining budget and
operating-cost estimate. All costs and capacities are synthetic assumptions from
`data/config/facility_catalog.json`; they do not describe the real airport. Construction
is refused when it would exceed a facility limit, miss a prerequisite, or exceed the
available budget, and a refused action changes nothing.

### Run tests

```bash
python -m pytest -q
```

### Run the retained AOC dashboard

```bash
streamlit run app.py
```

The dashboard is legacy functionality retained for its booking-transaction and
airline-economics logic. It is not the airport-builder game and must not be treated as
the new simulation engine.

## Data and demand status

The raw flight file is **synthetic** relative to a real airline schedule: there is no
provenance metadata, all flights use 180 seats, all departures are in the 06:00 UTC hour,
and duration is consistent with distance / 800 km/h. See
[`docs/DATA_VALIDATION.md`](docs/DATA_VALIDATION.md).

Passenger demand is generated from explicit synthetic route rates, category proportions,
WTP distributions and lead-time assumptions. It is not observed passenger behaviour and
has not been calibrated against real demand data.

## Retained legacy application

The original airline operations dashboard is kept under `legacy/aoc/` because it contains
working PostgreSQL booking-stress logic and the dashboard entrypoint still uses it. The
new simulation does not import it. Removal is not justified while that functionality is
still useful and the dashboard remains runnable.

## Documentation

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — module responsibilities and interfaces
- [`docs/DATA_DICTIONARY.md`](docs/DATA_DICTIONARY.md) — every dataset and table
- [`docs/INFRASTRUCTURE.md`](docs/INFRASTRUCTURE.md) — facilities, capacity units, construction economy
- [`docs/PASSENGER_FLOW.md`](docs/PASSENGER_FLOW.md) — arrivals, queues, blocking, metric definitions
- [`docs/FLIGHT_OPERATIONS.md`](docs/FLIGHT_OPERATIONS.md) — schedule, gates, boarding, outcome definitions
- [`docs/DATA_VALIDATION.md`](docs/DATA_VALIDATION.md) — validation findings and provenance
- [`docs/MIGRATION_MAP.md`](docs/MIGRATION_MAP.md) — what was moved, kept, replaced or retired
- [`progress.md`](progress.md) — milestone status and decisions

## Development rules

- Raw datasets are immutable; transform into `data/processed/`.
- Simulation code must not import Streamlit or the database layer.
- Facility capacities and costs belong in `data/config/facility_catalog.json`, not in
  simulation code.
- Never commit `.env` or credentials.
- Do not run `database/schema.sql` against a live database without a backup: it drops
  and recreates the tables.
