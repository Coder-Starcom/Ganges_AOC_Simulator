# How the simulator works

This page is the practical map of the repository: components, data flow, clock, metrics,
local setup and troubleshooting. Engineering detail remains in
[`ARCHITECTURE.md`](ARCHITECTURE.md), [`API.md`](API.md) and
[`GAME.md`](GAME.md).

## 1. Components

```mermaid
flowchart TB
    subgraph Browser
        R["React + TypeScript UI<br/>frontend/src"]
    end
    subgraph Server["FastAPI process"]
        A["api/app.py<br/>HTTP + WebSocket"]
        M["api/sessions.py<br/>in-memory GameSession"]
    end
    subgraph Python["Simulation and research packages"]
        S["simulation/<br/>demand, flow, flights"]
        O["optimisation/<br/>plan search"]
        X["experiments/<br/>runner, aggregation"]
    end
    D["data/scenarios/*.json"]
    C["data/config/facility_catalog.json"]
    N["data/processed/<br/>airport/route network"]
    R -->|"GET /api/scenarios<br/>POST /api/games/...<br/>WS /ws/games/{id}"| A
    A --> M
    M --> S
    D --> S
    C --> M
    N --> M
    O --> S
    X --> O
    X --> S
```

- The **Python engine** is authoritative. It generates demand, processes passengers,
  allocates gates and boards flights.
- The **FastAPI adapter** validates requests and holds one in-memory session per game. It
  contains no simulation formulas.
- The **React UI** renders snapshots. It never invents passenger movement or computes
  results locally.
- Scenario JSON, the facility catalogue and the airport network are committed inputs.
- The optimiser and experiments call the engine directly. They do not modify a game
  session.

There is no database, authentication, background worker or shared session store. A restart
loses all games.

## 2. From `/ideal` to a running game

1. The browser requests `/ideal`. FastAPI serves the SPA entry (`index.html`) if the
   frontend has been built; otherwise it returns a 404 saying the build is missing.
2. React detects the `/ideal` path and does **not** auto-create a game. It fetches
   `GET /api/scenarios`.
3. The API reads each playable scenario file and returns the summary, including
   `starting_capital_inr`, `initial_facilities` and the flight rows. The briefing uses the
   `ideal_morning` row to build its inventory and departure board.
4. **Take the operations desk** calls `POST /api/games` with
   `{"scenario_id": "ideal_morning"}`. The manager loads and validates the JSON, constructs
   the infrastructure, and returns a snapshot.
5. React subscribes to `/ws/games/{game_id}`. The server sends a complete snapshot on
   connect, then another after each accepted action.
6. **Start simulation** calls `POST /api/games/{game_id}/simulate` with
   `{"action": "start"}`. The engine computes the full window and records the result.
7. Pause/resume/advance move a **playback clock** through those recorded timestamps;
   snapshots show the counts at that clock. Reset restores the initial facilities and clears
   the run.

`GET /ideal` exists so direct navigation and refresh work when FastAPI serves the built
frontend. In the Vite development server, the SPA handles the route and proxies API/WS calls
to the backend.

## 3. Scenario data and validation

A playable scenario is a JSON file under `data/scenarios/`. It contains:

- `scenario_id`, `name`, `description`;
- `simulation` (start time, duration, step);
- `random_seed`, demand intensity and category/seasonality settings;
- `routes` (origin, destination, base daily rate);
- `infrastructure` (airport identity, starting capital, initial facilities);
- `flow` (arrival offsets, service distributions, required stages);
- `flights` (schedule, boarding windows, gate occupancy).

The loader rejects unknown or missing keys, invalid times, inconsistent boarding windows,
unknown facility types and other malformed values. Scenario loading is part of the tests,
so an edit that breaks the schema fails before it can reach the UI. The full field list is
in [`DATA_DICTIONARY.md`](DATA_DICTIONARY.md).

### Editing a scenario safely

Documentation does not change scenario behaviour, but if you experiment locally:

1. Copy the file to a new name rather than editing a committed scenario you want to keep.
2. Keep the same schema; do not add ad-hoc fields.
3. Use timezone-aware ISO timestamps and keep boarding start < boarding close < departure.
4. Run the scenario tests and a read-only load check:

```bash
.venv/Scripts/python.exe -m pytest -q tests/simulation tests/api
.venv/Scripts/python.exe - <<'PY'
from pathlib import Path
from simulation.scenario import Scenario
s = Scenario.load(Path("data/scenarios/your_scenario.json"))
print(s.scenario_id, s.simulation.start_time, s.simulation.duration_hours)
PY
```

5. If you add a new playable scenario, it must be explicitly listed in
   `PLAYABLE_SCENARIOS` in `api/sessions.py`; the API does not auto-discover arbitrary
   files.

Existing scenarios are inputs to the research record. Changing one changes what the game
produces; it does not retroactively change saved experiment results.

## 4. The simulation pipeline

For one run:

1. **Demand generation** draws passenger requests from route/category rates. Each request
   has a synthetic origin, destination, booking time, preferred departure, category,
   willingness to pay and baggage flag.
2. **Arrival adaptation** keeps only requests originating at the scenario airport; converts
   request time to airport arrival with a clipped random offset; clamps early arrivals and
   excludes late ones. It deliberately ignores preferred departure because that preference
   is not a confirmed schedule.
3. **Passenger flow** sends each passenger through check-in (if required) → security (if
   required) → post-security waiting area. Queues are FIFO; service channels are finite;
   the waiting area has finite storage and can block upstream.
4. **Gate allocation** assigns flights to gates by scheduled departure order, avoiding
   overlapping gate intervals. Flights with no free gate remain unallocated.
5. **Boarding** matches post-security passengers to allocated flights by destination, entry
   time before boarding close, and remaining seats.
6. **Summary** records counts, waits, queue lengths, utilisation, costs, gate/boarding
   outcomes and fingerprints.

Only step 2 onwards is airport-specific; the demand model is shared across scenarios.

## 5. Clock and playback

There are two time concepts:

- **Simulation time** is the eight-hour window (05:30–13:30 in `/ideal`). Demand is
  generated in 5-minute steps, and events carry exact timestamps.
- **Playback time** is `clock_minutes` from 0 to the horizon. It starts at 0 after
  `start` and advances by 30 or 60 minutes per button press (clamped to the horizon).
  Reaching the horizon marks the game `completed`.

Starting computes the entire run once. Playback does not re-simulate, so pausing or
advancing cannot change the result. This is a deliberate game design, not a live model.

## 6. Metric definitions

These are the values shown in the UI. They are end-of-window metrics except where marked as
playback counts.

| UI label | Definition | Notes |
|---|---|---|
| **Admitted** | Passengers accepted into terminal processing. | Excludes requests not originating at the airport or arriving after the horizon. |
| **Post-security** | Passengers who entered the waiting area. | Count at the horizon, not a live “currently airside” count. |
| **Unresolved** | Passengers still queueing, in service or blocked at the horizon. | Includes blocked-upstream passengers. |
| **Waiting now** | `playback.post_security − playback.boarded`. | A playback-derived count, not a queue-length measurement. |
| **Check-in mean / p95** | Waiting time from queue entry to service start. | p95 is shown only with at least 20 observations. |
| **Security mean / p95** | Same definition for security. | Service time is excluded from waiting time. |
| **Area occupancy** | Waiting-area occupants at the horizon / capacity. | A finite storage constraint. |
| **Blocking events** | Passengers who completed security while the area was full. | They wait upstream until space is released. |
| **Scheduled** | Number of scheduled flights. | `/ideal`: 8. |
| **Gated** | Flights that received a gate. | Others appear as unallocated. |
| **No gate** | Post-security passengers whose destination flights all lacked gates. | A service failure, not a queue wait. |
| **No seat** | Eligible passengers who found no remaining seat. | Finite seat capacity. |
| **Late** | Post-security passengers who entered after every allocated flight to their destination had closed boarding. | Not “late arrival at the airport” in the real sense. |
| **No flight** | Passengers whose destination has no scheduled flight at all. | `/ideal` has ATH and VIE demand with no flights. |
| **Boarded** | Passengers matched to a flight. | Boarded time is max(waiting-area entry, boarding start). |
| **Load factor** | `boarded ÷ seats offered`. | **Not** IATA's RPK/ASK load factor. |
| **Utilisation** | Busy channel minutes ÷ (units × horizon minutes). | Computed for counters and lanes; not gates. |

Other summary fields include completion rates, time-weighted mean/max queue length,
per-facility service stats, `operating_cost_for_horizon_estimate`, gate utilisation and
flow/boarding fingerprints. The raw shape is documented in [`API.md`](API.md).

### Bottleneck rule

The bottleneck panel is a measured hint with a fixed priority:

1. any flight with no free gate → **gates**;
2. any eligible passenger with no seat → **seats**;
3. any passenger blocked by the waiting-area capacity at the horizon → **waiting area**;
4. the higher mean check-in/security wait, if at least 0.5 minutes → that facility;
5. any passenger still processing at the horizon → **processing**;
6. otherwise → **no measured bottleneck**.

This is not an optimiser and does not compare the cost of fixing each constraint. It simply
names the first measured failure in that order.

## 7. Running locally

```bash
# Install (once)
.venv/Scripts/python.exe -m pip install -r requirements.txt
cd frontend && npm install && cd ..

# Development: two terminals
.venv/Scripts/python.exe -m uvicorn api.app:app --reload --port 8000
cd frontend && npm run dev     # http://localhost:5173
```

The Vite server proxies `/api` and `/ws` to `127.0.0.1:8000`. For a production-style single
server:

```bash
cd frontend && npm run build && cd ..
.venv/Scripts/python.exe -m uvicorn api.app:app --port 8000
# http://127.0.0.1:8000/ and /ideal
```

Tests and checks:

```bash
.venv/Scripts/python.exe -m pytest -q
cd frontend && npm run build
.venv/Scripts/python.exe scripts/smoke_game.py --base-url http://127.0.0.1:8000
```

The smoke script needs the API running. It creates a game, builds a lane, starts, advances
and resets.

## 8. Troubleshooting

| Symptom | Likely cause / fix |
|---|---|
| `/ideal` returns “frontend build not found” | Run `npm run build`; FastAPI serves `frontend/dist/index.html` only if it exists. |
| `/ideal` 404s but `/` works | Direct-route rewrite is missing in the deployment/static host. Locally, build the frontend and use FastAPI. |
| API calls fail from the Vite dev server | Backend not running on port 8000, or the proxy target changed. |
| Browser console shows CORS errors | The frontend origin is not in `CORS_ORIGINS`; restart the API after changing it. |
| `unknown scenario` | The id is not in `PLAYABLE_SCENARIOS` or the JSON is missing/corrupt. |
| Simulation fails validation | Check boarding windows, duplicate flight ids, facility limits and scenario keys. |
| WebSocket stays “polling” | Socket blocked; HTTP snapshot polling still updates the UI. |
| Results differ after a code/data change | Seeds reproduce only the same code and scenario inputs. A changed scenario or service rule changes the run. |

## 9. Intentionally not implemented

- database persistence, accounts, authentication or multiplayer;
- live/continuous simulation, incidents, weather or disruptions;
- aircraft types, turnaround tasks, pushback, taxiways, runways or takeoff queues;
- immigration, customs, transfer flows, baggage systems or retail;
- staff rostering, shifts, labour rules or maintenance;
- airline pricing, revenue, profit or route optimisation;
- automatic acceptance of optimiser recommendations;
- safety, security-threat or regulatory compliance modelling.

Deployment preparation and the optional persistence/auth proposals are separate documents
([`DEPLOYMENT.md`](DEPLOYMENT.md), [`PERSISTENCE.md`](PERSISTENCE.md),
[`AUTH.md`](AUTH.md)); they are not part of the simulation described here.

Back to: [“The First Wave”](IDEAL_SCENARIO.md) · Next:
[Research and limitations](RESEARCH_AND_LIMITATIONS.md)
