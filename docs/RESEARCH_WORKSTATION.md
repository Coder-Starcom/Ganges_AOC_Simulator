# Research Workstation Guide

This guide documents the Ganges AOC research dashboard: its purpose, workflow,
components, workspaces, metrics, persistence, deployment and limitations. It is
the detailed companion to the root [`README.md`](../README.md) and the API
reference in [`API.md`](API.md).

## 1. Purpose and scope

The workstation is a research instrument for studying airport infrastructure
allocation under synthetic demand. It connects four things:

1. A deterministic airport operations engine.
2. A budget-constrained infrastructure optimiser.
3. A reproducible experiment framework.
4. A web dashboard with a schematic 3D digital twin.

It is **not** an airport control system, a live operational feed, a game, or a
validated model of a specific real airport. The values are synthetic assumptions;
the conclusions are statements about those assumptions and seeds.

The intended questions are comparative: what happens to queues, boarding and
operating cost when demand, service variability, capacity or budget changes; and
which feasible construction/upgrade plan performs best under the engine's
objective.

## 2. Intended workflow

A typical research session follows this loop:

| Step | Workspace | Result |
|---|---|---|
| 1. Choose a scenario and overrides | Scenarios and runs | A reproducible run configuration |
| 2. Execute the run | Scenarios and runs | A completed engine run plus twin payload |
| 3. Inspect the replay | Overview / Digital twin | KPIs, charts, queue states, events, facility view |
| 4. Compare configurations | Results | Same-scenario run comparison and exports |
| 5. Search for a plan | Optimisation | A recommended feasible plan with baseline comparison |
| 6. Apply the recommendation | Optimisation → Evaluate this plan as a run | A new run with the plan applied through the engine |
| 7. Review committed studies | Experiments | Existing experiment artefacts, CIs and paired differences |

Replay is central: the engine is a batch simulator, so a run must finish before
there is anything to display. The dashboard replays stored timestamps. It never
pretends to be a live stream.

## 3. Components and how they connect

```text
data/scenarios/*.json
        │
        ▼
simulation/  ── run_flow ──► run_flights ──► engine state + timestamps
        │
        ▼
visualisation/  build_twin: layout, tracks, queues, series, events, KPIs
        │
        ▼
research/dashboard.py  executes, fingerprints and persists runs/jobs
        │
        ▼
api/research.py  /api/research/*  (FastAPI, additive to legacy game routes)
        │
        ▼
frontend/  React + TypeScript + Three.js research workstation
```

### Engine

`simulation/` is independent of the database and frontend. Scenarios define
demand, service variability, infrastructure and flights. The flow runner records
passenger state transitions; the flight runner adds gate allocation and boarding.
See [`ARCHITECTURE.md`](ARCHITECTURE.md),
[`PASSENGER_FLOW.md`](PASSENGER_FLOW.md) and
[`FLIGHT_OPERATIONS.md`](FLIGHT_OPERATIONS.md).

### Research service

`research/dashboard.py` loads a scenario, applies validated overrides, runs the
engine synchronously, builds the twin and writes two JSON files. Runs are content
addressed: the run id includes a fingerprint of the effective configuration, so
identical configurations resolve to the same id and store one artefact set.

### API

`api/research.py` exposes the research routes under `/api/research`. The existing
game adapter remains mounted but is not used by the workstation. Twin responses
are gzip-compressed by middleware. The API is stateless apart from files and the
in-process job store. Full request and response shapes are in [`API.md`](API.md).

### Frontend

The UI is a Vite/React application. `frontend/src/api.ts` is the single client for
all research requests. It reads `VITE_API_BASE` at build time:

- Empty → requests go to the same origin (FastAPI serving `frontend/dist`).
- Set → requests and export links go to that origin (split static/API deployment).

The Render static site rewrites every path to `index.html`. Without an API base,
`/api/...` therefore returns an HTML document with status 200. The client now
detects a non-JSON response and reports the API-base problem explicitly.

Three.js is lazy-loaded into its own chunk; the workstation shell does not block
on WebGL. The scene is built from twin payload data and nothing else.

## 4. Workspace reference

### 4.1 Overview

The landing view for a selected run.

- Eight KPIs at the replay timestamp: in airport, boarded, check-in queue,
  security queue, waiting-area occupancy, pooled mean terminal wait, flights
  operated and operating cost per hour.
- Replay viewport with the same timestamp as every panel.
- Charts: arrivals/boardings, passengers in the terminal (in airport, processing,
  waiting area, blocked), queues over time and facility utilisation.
- Run selector, export of the current run series (CSV/JSON) and a compact
  inspector.
- The top bar always marks the mode **Historical replay**; there is no live pause.

### 4.2 Digital twin / Airport operations

The detailed spatial and operational view.

- Layer toggles: queues, utilisation, walkways, congestion and aircraft.
- Cutaway roof, reset view, run selector.
- Passenger aggregation: one rendered agent represents 1, 2, 5 or 10 passengers.
  Group counts sum exactly to the real passenger count; metrics never use glyphs.
- Click a facility, aircraft or passenger group to inspect it at the current
  timestamp.
- Gate board lists only allocated flights. Taxi, runway and turnaround are not
  modelled, so no aircraft movement is animated beyond gate presence.
- Event log is derived from recorded queue peaks, capacity blocking and boarding;
  selecting an event seeks the replay clock.
- Facility status and a timestamp-consistency panel expose the exact counts at the
  selected minute.
- Operating context states the synthetic cost assumptions.

### 4.3 Scenarios and runs

The scenario catalogue is read from `data/scenarios/`. Six scenarios are replayable
in the current inventory.

The run form exposes only engine-supported overrides:

| Field | Meaning | Constraints |
|---|---|---|
| Seed | Demand/service random stream | Non-negative integer |
| Demand intensity | Multiplier on generated demand | `(0, 10]` |
| Starting capital | Budget available to the scenario | `>= 0` INR |
| Facility counts | Initial units by facility type | Positive integers |
| Check-in CV | Lognormal service variability | Scenario-supported float |
| Security CV | Lognormal service variability | Scenario-supported float |
| Label | Human-readable run name | Optional |

Creating a run executes it synchronously, persists the summary and twin, selects
it and opens the digital twin. Validation errors are shown before any request.
Completed runs are listed with scenario, seed, timestamp and KPI summary.

### 4.4 Experiments

This workspace reads committed artefacts under
`research/experiments/results/`; it does not create new experiment grids.

- Experiment designs: committed configurations, descriptions and artefact status.
- Recorded run counts, failures and environment metadata.
- Cell means with 95% confidence intervals.
- Paired policy comparisons: the difference is first minus second over recorded
  seeds, with a 95% CI.
- CSV/JSON export of the selected artefact.

"Run a policy comparison" submits a **new optimisation job** using the existing
beam-search solver and baselines. It is not added to the committed experiment
artefacts and should not be read as a new completed experiment.

A confidence interval excluding zero is evidence about the recorded seeds, not a
universal operational claim.

### 4.5 Operational optimisation

The optimisation workspace submits a background job to a single worker.

Configuration exposed in the UI and API:

| Parameter | Default | Range / note |
|---|---|---|
| Scenario | Required | Must include flow and flight operations |
| Seed | Scenario seed | Non-negative integer |
| Demand intensity | Scenario value | `(0, 10]` |
| Facility units | Scenario inventory | Positive integer map |
| Budget override | Scenario budget | `>= 0` INR, hard constraint |
| Beam width | 2 | 1–3 |
| Max depth | 6 | 0–8 |
| Search seed | Scenario seed | Non-negative integer |
| Evaluation seeds | Base, base+1, base+2 | At most 5 |

The solver performs beam search over construction and upgrade actions. Every
candidate is realised and evaluated with the real flow and flight runners; there
is no analytical waiting-time surrogate.

- **Objective:** passenger wait, operating cost, capital charge and penalties. All
  monetary weights are synthetic.
- **Baselines:** no investment and greedy bottleneck, evaluated on the same
  validation seeds.
- **Budget:** hard constraint; facility and upgrade limits are enforced by the
  engine.
- **Progress:** not streamed by the solver. The UI shows elapsed time, never a
  fabricated percentage.
- **Global optimality:** not claimed.
- **Result:** recommended actions, capital expenditure, objective, comparison table
  and improvement versus no investment.

"Evaluate this plan as a run" re-applies the recommended plan and creates a new
persisted run. It does not mutate the original run or any live state. A completed
job is persisted; queued/running jobs exist only in memory.

### 4.6 Results and comparisons

Select up to three completed runs.

- Default selection prefers runs from the same scenario; this is deliberate.
- If selected runs differ in scenario id or window length, a warning explains that
  the comparison is cross-scenario and not like-for-like.
- Headline metrics are end-of-window values with no cross-run normalisation.
- Overlaid charts are aligned on simulation minute; each run keeps its own demand
  realisation.
- Run configuration shows exact overrides recorded with each run.
- Committed experiments are shown independently of the selected runs.
- Export links use the same API base as requests.

### 4.7 Research documentation

The in-app Documentation workspace summarises the model, metric definitions,
digital-twin provenance, API surface and known limitations. This file is the
long-form companion for onboarding, operation and review.

## 5. Metrics and replay semantics

| Metric | Definition |
|---|---|
| In airport | Cumulative arrivals minus cumulative boardings at the replay minute |
| Queue length | Passengers who joined a facility-type queue minus those whose service has started |
| Utilisation | Recorded service-interval overlap ÷ (operational channels × window) |
| Mean wait | Mean recorded wait before service; pooled values weight by passengers served |
| Wait p95 | Maximum of per-stage p95 values, not a pooled-distribution p95 |
| Gate utilisation | Allocated gate-occupancy minutes ÷ available gate-minutes |
| Flights operated | Flights with a gate allocation; unallocated flights are reported separately |
| Operating cost | Synthetic catalogue cost per hour of the current inventory |
| Flight delay | Not computed: the schedule has no actual-departure record |

Replay rules:

- Every visual and panel reads one replay minute.
- The clock may pause, scrub and change speed because it is replaying a completed
  run. This is not a live pause.
- Scrubbing never mutates the stored run or its metrics.
- The scene shows only facilities present in the scenario inventory.
- Aircraft appear only while a gate allocation is active.
- Runway, taxiway, baggage handling, immigration, staffing and disruption are not
  modelled and are not rendered.

### Digital-twin provenance

**Recorded by the engine:** passenger state, facility assignment, queue entry,
service start/finish, waiting-area entry, blocking duration, boarding time, gate
allocation and flight schedule.

**Derived for presentation:** coordinates, queue slot positions, seat positions and
walk paths. Queue slots use the real FIFO rank; service positions use the assigned
channel; boarding walks end at the allocated gate. A connector walk may start
shortly before a recorded transition so movement is continuous, but a passenger
never arrives at a facility before the engine event. Track interpolation never
extrapolates beyond the recorded samples.

The 3D layout is a schematic in metres. It is inventory-driven and deterministic,
not a surveyed or CAD plan of Delhi airport.

## 6. Persistence and deployment behaviour

| Artefact | Location | Survives restart? |
|---|---|---|
| Run summary | `data/processed/research_runs/<run_id>.json` | Yes, if the filesystem persists |
| Twin payload | `data/processed/research_runs/<run_id>.twin.json` | Yes, if the filesystem persists |
| Completed optimisation job | `data/processed/optimisation_runs/dashboard_<job_id>.json` | Yes, if the filesystem persists |
| Queued/running job | Process memory | No |
| Failed job | Process memory only | No |
| Experiment artefacts | `research/experiments/results/` (committed) | Yes |
| Legacy game sessions | Process memory | No |

`data/processed/` is gitignored. Render's free services use an ephemeral
filesystem: runs, twin payloads and completed jobs are lost when the service
sleeps, restarts or redeploys. The deployed workstation has no database, no
authentication and no cross-worker job sharing. Run and job ids from a previous
instance may therefore return 404 after a restart.

Exports are generated from stored files; they do not recompute the engine.

## 7. Local setup

Requirements: Python 3.10+ (tested 3.12.9), Node 18+ and npm. On Windows the
virtualenv interpreter is `.venv/Scripts/python.exe`.

```bash
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt

cd frontend
npm install
npm run build
cd ..

.venv/Scripts/python.exe -m uvicorn api.app:app --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000>; FastAPI mounts `frontend/dist` if it exists.

For UI development, run the API with `--reload` and start `npm run dev`. The Vite
dev server proxies `/api` and `/ws` to port 8000, so no base URL is needed.

### Environment variables

| Variable | Service | Purpose |
|---|---|---|
| `VITE_API_BASE` | Frontend build | API origin for split deployments; empty means same origin |
| `CORS_ORIGINS` | API runtime | Comma-separated allowed frontend origins |
| `DATABASE_URL` | Legacy dashboard only | Not used by the research workstation |
| `PYTHON_VERSION` | Render | Python runtime version |
| `NODE_VERSION` | Render | Node runtime version |

Never place secrets in `VITE_*` variables: they are inlined into the public bundle.

### Tests

```bash
.venv/Scripts/python.exe -m pytest -q
cd frontend
npm test
npm run typecheck
npm run build
```

At the time of this guide the suites were **374 backend tests** and **22 frontend
tests**; the frontend includes API-base regression tests. Run the commands rather
than relying on these counts, which will change.

## 8. Deploying on Render

`render.yaml` defines two services:

1. **`ganges-airport-api`** — Python web service.
   - Start: `uvicorn api.app:app --host 0.0.0.0 --port $PORT`
   - Health check: `/api/health`
   - Runtime env: `CORS_ORIGINS=https://<frontend-host>`
2. **`ganges-airport-web`** — static site.
   - Root: `frontend`; build `npm ci && npm run build`; publish `./dist`
   - Rewrite `/*` → `/index.html` for client-side routing
   - Build-time env: `VITE_API_BASE=https://<api-host>`

Because Vite inlines the base at build time, changing `VITE_API_BASE` requires a
new static-site build; it has no effect on an existing bundle.

A `404 {"detail":"Not Found"}` on the API root is expected: the API has no `/`
route. The health check is `/api/health`. A `200 text/html` response for
`/api/health` on the **static** host is not an API success; it is the SPA
fallback and indicates a missing/ignored `VITE_API_BASE`.

No persistent disk is configured. See section 6 for what that means.

## 9. Assumptions and limitations

- Demand, service times, capacities, capital and operating costs are synthetic.
- The schedule is synthetic; there is no actual-departure record, so delay is not
  a metric.
- The model is batch, not streaming; the dashboard is historical replay.
- The 3D terminal is schematic and presentation-only; coordinates are derived.
- Runway, taxiway, turnaround, aircraft rotation, baggage, immigration, staffing,
  security screening rules and disruption are outside the model.
- Gate allocation is greedy, not optimised.
- Waiting-area seat placement is illustrative; only occupancy is modelled.
- Optimisation is heuristic beam search, not a global-optimality proof.
- No authentication, multi-user collaboration or durable database storage exists.
- The legacy game adapter remains in the codebase but is not the research platform.

## 10. Troubleshooting

| Symptom | Likely cause | Action |
|---|---|---|
| `API offline`, `Unexpected token '<'` | Frontend calling the static host; missing/ignored `VITE_API_BASE` | Set `VITE_API_BASE` to the API origin and rebuild the static site |
| `Expected JSON from ... received text/html` | Same as above; new explicit diagnostic | Check the API base in the deployed bundle |
| CORS error in the browser | API `CORS_ORIGINS` does not include the exact frontend origin | Set the full `https://` origin and restart the API |
| First request takes tens of seconds | Render free-tier cold start | Retry; the client reports unreachable until the service wakes |
| Runs list empty after redeploy | Ephemeral filesystem | Recreate runs; persistence is not configured |
| Optimisation job stuck/failed | Single worker busy or solver error | Poll status; read the job error; retry after completion |
| API root 404 | Expected | Use `/api/health` or `/docs` |

## 11. Related documentation

- [`README.md`](../README.md) — overview, quickstart, screenshots
- [`API.md`](API.md) — endpoints and payload semantics
- [`ARCHITECTURE.md`](ARCHITECTURE.md) — module boundaries
- [`PASSENGER_FLOW.md`](PASSENGER_FLOW.md) — queue and metric definitions
- [`FLIGHT_OPERATIONS.md`](FLIGHT_OPERATIONS.md) — schedule, gates and boarding
- [`OPTIMISATION.md`](OPTIMISATION.md) — formulation and search
- [`EXPERIMENTS.md`](EXPERIMENTS.md) — experimental design and statistics
- [`DEPLOYMENT.md`](DEPLOYMENT.md) — Render setup and verification checklist
- [`DATA_VALIDATION.md`](DATA_VALIDATION.md) — synthetic data provenance
