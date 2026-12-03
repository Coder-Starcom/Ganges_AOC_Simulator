# Ganges Airport — Build, Operate & Optimise

An airport management game and a mathematically grounded simulation/optimisation
research framework. The long-term question is:

> How can airports allocate infrastructure resources to handle changing passenger
> demand while controlling operating costs and passenger waiting times?

The project is built in nine milestones. **Milestones 1 and 2 are complete**: the
repository is restructured and validated, and a deterministic passenger-demand engine
with a configurable simulation clock is operational. Milestone 3 (airport infrastructure
and construction economy) has not started.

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
│   └── scenarios/             # reproducible scenario configuration
├── simulation/                # database- and frontend-independent simulation core
│   ├── core/                  # clock, event ordering, random streams
│   ├── passengers/            # passenger models, categories, demand generation
│   └── airport/               # validated airport/route network
├── scripts/                   # validation and scenario CLIs
├── database/                  # PostgreSQL schema, config, migrations
├── legacy/aoc/                # retained airline booking/pathfinding dashboard
├── research/                  # EDA, database inspection, experiment workspace
├── tests/
│   ├── simulation/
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

Demand requests are deliberately **not** bookings. The engine stops at the
request/candidate-itinerary stage; check-in, queues, boarding, construction and
optimisation are later milestones.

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
- [`docs/DATA_VALIDATION.md`](docs/DATA_VALIDATION.md) — validation findings and provenance
- [`docs/MIGRATION_MAP.md`](docs/MIGRATION_MAP.md) — what was moved, kept, replaced or retired
- [`progress.md`](progress.md) — milestone status and decisions

## Development rules

- Raw datasets are immutable; transform into `data/processed/`.
- Simulation code must not import Streamlit or the database layer.
- Never commit `.env` or credentials.
- Do not run `database/schema.sql` against a live database without a backup: it drops
  and recreates the tables.
