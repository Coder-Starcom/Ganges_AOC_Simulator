# Ganges AOC — Airport Operations Research Workstation

A deterministic airport simulation and optimisation framework with a 3D digital
twin and a research dashboard. The workstation answers a practical question:

> How should airport infrastructure be allocated to absorb changing passenger
> demand without excessive waiting times or operating cost?

It is a research instrument, not a game and not a live operations console. The
engine runs complete deterministic scenarios; the dashboard **replays recorded
runs** and exposes the underlying timestamps, queue ranks, allocations and
metrics.

![Operations overview](docs/screenshots/overview.png)

## What it does

- **Simulation** — synthetic passenger demand, terminal queues, service channels,
  flights, deterministic gate allocation and boarding, all over explicit
  timestamps.
- **Optimisation** — budget-constrained beam search over construction and upgrade
  actions, evaluated by the real engine and compared with no-investment and greedy
  baselines.
- **Experiments** — reproducible grids with disjoint planning/evaluation seeds,
  confidence intervals, CSVs, figures and policy comparisons.
- **3D digital twin** — a schematic terminal built only from scenario inventory.
  Passenger groups and aircraft are placed from recorded engine states, not from
  invented coordinates.
- **Research dashboard** — seven workspaces for overview, twin, scenarios, runs,
  experiments, optimisation, comparisons and documentation.
- **Exports** — run summaries and twin payloads as JSON/CSV; optimisation plans can
  be materialised as new runs without mutating history.

## Status

This is a research prototype. The simulation, optimiser, experiment framework,
twin derivation and dashboard are implemented and tested. Data is synthetic: the
schedule, costs, capacities and demand are explicit scenario assumptions, not
measurements of the real Delhi airport.

No public deployment is claimed. Deployment configuration is retained in
[`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md); no deployment step was run as part of
this work.

## Historical replay, not live operations

The engine is batch-based. There is therefore **no live mode and no live pause
control** anywhere in the application:

- The dashboard always labels its state **Historical replay**.
- The replay clock may be paused, scrubbed and speeded up because it is reading a
  completed run.
- The header timestamp is the replay timestamp, never a wall-clock "live" claim.
- The 3D scene is a presentation of recorded state at that timestamp.

Everything shown in the twin is derived deterministically from engine outputs:

| Element | Source |
|---|---|
| Passenger positions | Walk paths between inventory facilities, timed by recorded phase timestamps |
| Queue slots | Real FIFO rank at the timestamp, capped to the visible queue |
| Service position | The channel the engine assigned |
| Boarding position | The gate the engine allocated |
| Aircraft | Present only while that flight holds a gate allocation |
| Runway, baggage, immigration geometry | **Not modelled and not rendered** |

The scene is a **schematic in metres**, not a surveyed terminal. Facilities are
laid out deterministically from scenario inventory. Track interpolation is a
presentation-layer estimate; the timestamps that bracket each segment and every
count are engine data.

## Architecture

```text
simulation/      Deterministic engine: demand, queues, service, flights, boarding
optimisation/    Budget-constrained plan search and baselines
experiments/     Reproducible experiment grids, statistics, artefacts
research/        Analysis plus the dashboard service (runs, jobs, persistence)
visualisation/   Read-only twin layer: layout, tracks, series, payload assembly
api/             FastAPI application (existing game adapter + additive research API)
frontend/        React + TypeScript + Three.js research workstation
docs/            Architecture, data, flight, optimisation, API and validation docs
legacy/aoc/      Retained airline booking/pathfinding dashboard (not imported)
```

The twin is a **separate read-only layer**. It does not change engine modules,
existing game routes or experiment outputs. Research runs are persisted under
`data/processed/research_runs/` (gitignored) with a content-addressed fingerprint,
summary, config and derived twin payload.

The frontend loads Three.js lazily into its own bundle. No engine geometry is
invented for passenger flow: passenger walking is presentation interpolation
between real phase timestamps.

## Quickstart

Requirements: Python 3.10+ (tested on 3.12.9), Node 18+ and npm.

```bash
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt

cd frontend
npm install
npm run build
cd ..
```

Build the UI, then start the API/static server:

```bash
.venv/Scripts/python.exe -m uvicorn api.app:app --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000>. For UI development:

```bash
.venv/Scripts/python.exe -m uvicorn api.app:app --reload --port 8000
cd frontend && npm run dev
```

The dev server proxies `/api` to port 8000; open <http://localhost:5173>.

Create a run from the dashboard (**New run**) or directly:

```bash
curl -X POST http://127.0.0.1:8000/api/research/runs \
  -H 'Content-Type: application/json' \
  -d '{"scenario_id":"ideal_morning","label":"Baseline morning","seed":731}'
```

`ideal_morning` produces 948 admitted passengers and 8 flights on the reference
seed; the twin payload is roughly 1.3 MB before gzip.

## API

The legacy game adapter remains available. The additive research API is documented
in [`docs/API.md`](docs/API.md):

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/research/scenarios` | Scenario inventory and parameters |
| POST / GET | `/api/research/runs` | Create or list completed runs |
| GET | `/api/research/runs/{id}` | Stored run summary |
| GET | `/api/research/runs/{id}/twin` | Gzip twin payload (layout, tracks, series) |
| GET | `/api/research/runs/{id}/export?format=json\|csv` | Export run data |
| GET | `/api/research/experiments` | Committed experiment artefacts |
| POST | `/api/research/optimisations` | Submit a background optimisation |
| GET | `/api/research/optimisations/{job}` | Poll job status/result |
| POST | `/api/research/optimisations/{job}/materialise` | Turn a plan into a replayable run |

Optimisation jobs run in a single background worker. The solver reports no
intermediate progress, so the UI shows elapsed time and a running state rather
than a fabricated percentage.

## Engine commands

```bash
python scripts/run_scenario.py --scenario data/scenarios/normal_demand.json
python scripts/run_flow.py --scenario data/scenarios/flow_constrained.json
python scripts/run_flights.py --scenario data/scenarios/flight_bottleneck.json
python scripts/optimise_airport.py --scenario data/scenarios/flight_bottleneck.json
python scripts/run_experiments.py --config data/experiments/main_grid.json
```

All commands write to `data/processed/` or `research/experiments/results/` and are
reproducible from scenario + seed.

## Tests

```bash
.venv/Scripts/python.exe -m pytest -q
cd frontend && npm test
cd frontend && npm run typecheck && npm run build
```

The dashboard phase is covered by:

- `tests/visualisation/test_twin.py` — deterministic layout, timestamp ordering,
  queue ranks, exact aggregation counts, engine-consistent series.
- `tests/api/test_research_api.py` — real engine integration, run/twin/export,
  experiment artefacts, optimisation job lifecycle and materialisation, legacy
  route compatibility.
- `frontend/src/__tests__`, `frontend/src/lib/__tests__` — interpolation, exact
  aggregation, formatting, navigation and the absence of live-pause controls.

## Screenshots

All captures come from the built UI replaying real runs.

| View | Image |
|---|---|
| Overview + twin | [`overview.png`](docs/screenshots/overview.png) |
| Airport operations | [`operations.png`](docs/screenshots/operations.png) |
| Scenarios and runs | [`scenarios.png`](docs/screenshots/scenarios.png) |
| Experiment artefacts | [`experiments.png`](docs/screenshots/experiments.png) |
| Operational optimisation | [`optimisation.png`](docs/screenshots/optimisation.png) |
| Results comparison | [`results.png`](docs/screenshots/results.png) |
| Research documentation | [`documentation.png`](docs/screenshots/documentation.png) |

Regenerate them against a running server:

```bash
.venv/Scripts/python.exe scripts/capture_screenshots.py
```

## Data and limitations

- All demand, schedule, capacity and cost values are **synthetic assumptions**.
  See [`docs/DATA_VALIDATION.md`](docs/DATA_VALIDATION.md).
- The 3D layout is schematic and inventory-driven; it is not a real terminal
  survey, and runway, baggage and immigration processes are outside the engine.
- Taxiway and runway movement are not modelled; aircraft appear only at allocated
  gates.
- Historical comparisons are only like-for-like within the same scenario and
  window. The Results workspace warns when scenarios or durations differ.
- Optimisation is beam search, not a proof of global optimality; the UI reports
  "global optimality claimed: no".
- The legacy dashboards (`app.py`, `/ideal`, game sessions) are retained for their
  original functionality and are not part of the research workstation.

## Documentation

- [`docs/RESEARCH_WORKSTATION.md`](docs/RESEARCH_WORKSTATION.md) — detailed dashboard guide: workflow, workspaces, metrics, persistence and deployment
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — module responsibilities
- [`docs/API.md`](docs/API.md) — game and research endpoints
- [`docs/PASSENGER_FLOW.md`](docs/PASSENGER_FLOW.md) — queues, blocking and metrics
- [`docs/FLIGHT_OPERATIONS.md`](docs/FLIGHT_OPERATIONS.md) — schedule, gates, boarding
- [`docs/OPTIMISATION.md`](docs/OPTIMISATION.md) — formulation and search
- [`docs/EXPERIMENTS.md`](docs/EXPERIMENTS.md) — experimental design and statistics
- [`docs/DATA_DICTIONARY.md`](docs/DATA_DICTIONARY.md) — datasets and tables
- [`docs/README.md`](docs/README.md) — guided aviation and simulator reading
- [`progress.md`](progress.md) — canonical phase log, verification and commits

## Development rules

- Raw datasets are immutable; write derived data to `data/processed/`.
- Simulation code must not import Streamlit, the database layer or the frontend.
- Facility capacities and costs belong in `data/config/facility_catalog.json`.
- Presentation must never invent engine state: derive from recorded timestamps.
- Never commit `.env`, credentials, generated runs or screenshot browser profiles.
- Do not run `database/schema.sql` against a live database without a backup.
