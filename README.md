# Ganges Airport — Build, Operate & Optimise

An airport management game and a mathematically grounded simulation/optimisation
research framework. The long-term question is:

> How can airports allocate infrastructure resources to handle changing passenger
> demand while controlling operating costs and passenger waiting times?

The project is built through nine milestones. The repository contains a validated
deterministic demand and airport-flow engine, scheduled flights with gate allocation and
boarding, an interactive React/PixiJS game over FastAPI, a budget-constrained optimiser,
a reproducible experiment framework, a research paper and an audit. A story-driven
`/ideal` scenario adds a fictional morning briefing over the same engine. Deployment
configuration is prepared but **no public deployment is claimed**; see
[`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md).

For the guided aviation and simulator documentation, start at
[`docs/README.md`](docs/README.md).

## Repository layout

```text
GANGES_AIRPORT/
├── app.py                     # Streamlit entrypoint (retained AOC dashboard)
├── api/                       # FastAPI game adapter and in-memory sessions
├── frontend/                  # React + TypeScript + PixiJS game UI
├── README.md
├── progress.md                # canonical progress log
├── requirements.txt
├── Cost.md                    # legacy unit-economics reference
├── data/
│   ├── raw/                   # immutable original datasets
│   ├── processed/             # headed/validated copies + validation reports
│   ├── scenarios/             # reproducible scenario configuration
│   ├── experiments/           # experiment grids (demand, budget, service, seeds)
│   └── config/                # facility catalogue (capacities, costs, limits)
├── simulation/                # database- and frontend-independent simulation core
│   ├── core/                  # clock, event ordering, random streams
│   ├── passengers/            # passenger models, categories, demand generation
│   ├── airport/               # validated airport/route network
│   ├── infrastructure/        # facilities, construction transactions, economy
│   ├── operations/            # arrivals, queues, service, flow metrics
│   └── flights/               # schedule, gate allocation, boarding
├── optimisation/              # budget-constrained plan search and baselines
├── experiments/               # experiment config, runner, aggregation and plots
├── paper/                     # Overleaf-compatible manuscript and generated assets
├── scripts/                   # validation, scenario, flow, flight, optimiser and experiment CLIs
├── database/                  # PostgreSQL schema, config, migrations
├── legacy/aoc/                # retained airline booking/pathfinding dashboard
├── research/                  # EDA, database inspection, saved experiment results
├── tests/
│   ├── simulation/
│   ├── infrastructure/
│   ├── operations/
│   ├── flights/
│   ├── optimisation/
│   ├── experiments/
│   ├── api/
│   └── integration/
└── docs/                      # architecture, data dictionary, APIs, validation, migration
```

The legacy `research/` notebooks and database inspection scripts are retained. Saved
experiment artifacts live under `research/experiments/results/`.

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
request/candidate-itinerary stage; the separate flow and flight runners model what
happens to those passengers inside the terminal.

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

### Optimise infrastructure spending

```bash
python scripts/optimise_airport.py --scenario data/scenarios/flight_bottleneck.json
python scripts/optimise_airport.py \
  --scenario data/scenarios/flight_gate_constrained.json \
  --seeds 202,203,204 --json data/processed/optimisation_gate.json
```

This evaluates construction and upgrade plans with the real flow/flight engine under a
capital budget and compares the recommendation with a no-investment and a greedy
bottleneck baseline. It never changes the game state. Objective weights, capacities and
costs are synthetic assumptions documented in
[`docs/OPTIMISATION.md`](docs/OPTIMISATION.md).

### Run reproducible experiments

```bash
python scripts/run_experiments.py --config data/experiments/main_grid.json
python scripts/run_experiments.py --config data/experiments/service_variability.json
```

Each experiment varies demand level, capital budget, service variability and independent
seeds, compares the optimiser with the no-investment and greedy-bottleneck baselines,
and writes raw JSONL records, grouped statistics with 95% confidence intervals, paired
policy comparisons, CSV tables and figures under
`research/experiments/results/<experiment_id>/`. Planning seeds are disjoint from
evaluation seeds. Re-running resumes unfinished cells; `--aggregate-only`, `--plots-only`
and `--force` control the other modes. Methodology, actual results and limitations are in
[`docs/EXPERIMENTS.md`](docs/EXPERIMENTS.md).

### Run tests

```bash
python -m pytest -q
```

### Play the airport game

Start the backend (and the Vite dev server in a second terminal):

```bash
.venv/Scripts/python.exe -m uvicorn api.app:app --reload --port 8000
cd frontend && npm install && npm run dev
```

Open <http://localhost:5173>. Choose a scenario, build facilities within the displayed
budget, start the simulation, advance the playback clock and inspect queues, waits,
flight/gate/boarding outcomes and the current bottleneck. **Reset** returns to the
starting infrastructure and budget.

To run the built UI from FastAPI alone:

```bash
cd frontend && npm run build
cd .. && .venv/Scripts/python.exe -m uvicorn api.app:app --port 8000
# open http://localhost:8000
```

Setup details, controls, session policy, bottleneck rule and limitations are in
[`docs/GAME.md`](docs/GAME.md). The endpoint reference is in
[`docs/API.md`](docs/API.md). A repeatable end-to-end smoke test:

```bash
.venv/Scripts/python.exe scripts/smoke_game.py --base-url http://127.0.0.1:8000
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

- [`docs/README.md`](docs/README.md) — guided learning path: aviation context, the `/ideal` scenario, simulator mechanics and limitations
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — module responsibilities and interfaces
- [`docs/DATA_DICTIONARY.md`](docs/DATA_DICTIONARY.md) — every dataset and table
- [`docs/INFRASTRUCTURE.md`](docs/INFRASTRUCTURE.md) — facilities, capacity units, construction economy
- [`docs/PASSENGER_FLOW.md`](docs/PASSENGER_FLOW.md) — arrivals, queues, blocking, metric definitions
- [`docs/FLIGHT_OPERATIONS.md`](docs/FLIGHT_OPERATIONS.md) — schedule, gates, boarding, outcome definitions
- [`docs/OPTIMISATION.md`](docs/OPTIMISATION.md) — formulation, objective, search method, baselines
- [`docs/EXPERIMENTS.md`](docs/EXPERIMENTS.md) — experimental design, results, statistics, reproducibility
- [`docs/AUDIT.md`](docs/AUDIT.md) — M9 repository audit, security findings and deployment blockers
- [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) — Render Blueprint, environment variables, free-tier behaviour and verification checklist
- [`docs/IDEAL_SCENARIO.md`](docs/IDEAL_SCENARIO.md) — `/ideal` story scenario, design values, player flow and known inconsistencies
- [`docs/GLOSSARY.md`](docs/GLOSSARY.md) — aviation and simulator terms
- [`docs/REFERENCES.md`](docs/REFERENCES.md) — foundational and current sources used in the guides
- [`docs/PERSISTENCE.md`](docs/PERSISTENCE.md) — proposed saved-airport schema and migration plan (not applied)
- [`docs/AUTH.md`](docs/AUTH.md) — proposed optional Google sign-in design (not implemented)
- [`paper/main.tex`](paper/main.tex) — research paper (Overleaf-compatible; see [`paper/README.md`](paper/README.md))
- [`docs/GAME.md`](docs/GAME.md) — game setup, controls, session policy, playback and limitations
- [`docs/API.md`](docs/API.md) — game API endpoints, validation and snapshots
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
