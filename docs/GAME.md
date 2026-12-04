# Interactive Game (Milestone 6)

The first playable interface over the verified Python engine. The player inspects an
airport, builds or upgrades facilities within budget, runs the simulation, observes
passenger-processing and boarding outcomes, and compares the result with the starting
state.

The Python engine remains authoritative. The frontend never simulates demand, queues,
gates or boarding; it renders snapshots returned by FastAPI.

`/ideal` is an additional frontend route over the same engine. Its briefing, departure
board and story beats add no simulation logic. See
[`IDEAL_SCENARIO.md`](IDEAL_SCENARIO.md) for the scenario and its known labelling gaps.

## Architecture

```
React + TypeScript UI (PixiJS scene)
        │  HTTP commands + snapshots
        │  WebSocket live updates (snapshot on connect/reconnect)
        ▼
FastAPI (api/app.py, api/sessions.py)
        │  validated construction and simulation actions
        ▼
Python engine
  simulation/infrastructure  budget, facilities, upgrades
  simulation/operations       demand, queues, service, waiting area
  simulation/flights          schedule, gates, boarding
```

- The API is a thin adapter: it contains no simulation formulas.
- Sessions are in memory and hold only engine objects plus playback state.
- The built frontend (`frontend/dist`) is served by FastAPI at `/` when it exists; during
  development Vite serves the UI and proxies `/api` and `/ws` to the backend.

## Setup and run (Windows, Git Bash)

From the project root:

```bash
# Python environment (already provisioned in this repository)
.venv/Scripts/python.exe -m pip install -r requirements.txt

# Frontend dependencies
cd frontend
npm install
```

Run the backend:

```bash
.venv/Scripts/python.exe -m uvicorn api.app:app --reload --port 8000
```

Run the frontend dev server in a second terminal:

```bash
cd frontend
npm run dev
```

Open <http://localhost:5173>. The Vite dev server proxies API and WebSocket requests to
`127.0.0.1:8000`.

Production-style single server:

```bash
cd frontend && npm run build
cd ..
.venv/Scripts/python.exe -m uvicorn api.app:app --port 8000
```

Open <http://localhost:8000>. The API still lives under `/api` and the WebSocket under
`/ws`.

On other shells use the equivalent commands (`python -m uvicorn ...`, `npm run dev`);
the code itself is platform-independent.

## Playing

1. Choose a scenario in the header (all six scenarios are playable, including
   `ideal_morning`). The story route `/ideal` opens a briefing first; **Take the
   operations desk** then starts `ideal_morning` in the normal game UI.
2. Inspect the starting budget, facilities and capacity table on the left. The PixiJS
   map shows the terminal footprint, counters, security lanes, waiting area and gates.
3. Pick a facility type and unit count. The preview card shows the capital cost and the
   budget remaining **before** the action is confirmed.
4. Press **Build**. Click any unit on the map (or use the inspector) to see its details;
   upgradeable facilities show an upgrade cost and button.
5. Press **Start simulation**. The engine runs the full deterministic window and the
   playback clock begins at 0.
6. **Pause**, **Resume**, **Advance +30m/+60m** move through the recorded run. The map
   and metrics update from backend snapshots only.
7. Read the bottleneck card, passenger-flow metrics, flight/boarding outcomes and the
   "Compared with start" table.
8. **Reset** restores the initial facilities and budget and clears the run.

Construction or upgrading after a run clears that run: results always correspond to the
current infrastructure.

### Playback semantics

The engine computes one deterministic window per run (demand, queues, flights). Start
computes that window; pause/resume/advance control a playback clock through the recorded
passenger and boarding timestamps. The UI reports arrived, in-processing, waiting and
boarded counts at the current clock, so no decorative movement is invented. Metrics are
end-of-window results from the same run and are labelled as such in the game panel.

### Bottleneck rule

The hint comes from measured metrics, in this priority order:

1. Any flight with no free gate → **gates**.
2. Any eligible passenger with no seat → **seats**.
3. Any passenger blocked by the waiting-area capacity → **waiting area**.
4. Highest mean check-in/security wait when it is at least 0.5 minutes → that facility.
5. Any passenger still processing at the horizon → **processing**.
6. Otherwise → **no measured bottleneck**.

## Session policy

- One in-memory session per created game; no authentication, no persistence, no
  multiplayer.
- Sessions are independent and are lost when the API process stops.
- All numeric inputs are validated by Pydantic and then by the engine. Invalid actions
  return an error and leave both infrastructure and run results unchanged.
- Actions are serialised per session with a lock.

## Tests and evidence

```bash
.venv/Scripts/python.exe -m pytest -q tests/api
cd frontend && npm run build
```

`tests/api/` covers request validation, survives-invalid-action state, construction,
upgrades, previews, simulation state transitions, advance clamping, reset, WebSocket
reconnect snapshots and frontend/backend contract keys.

`scripts/smoke_game.py` is the repeatable end-to-end test. With the API running:

```bash
.venv/Scripts/python.exe scripts/smoke_game.py --base-url http://127.0.0.1:8000
```

It creates a game, checks budget/facilities, previews and builds a security lane, starts
the simulation, advances 120 minutes, checks flow and boarding outcomes, then resets and
verifies the initial state.

### Manual browser check (not automated)

1. Open the UI, confirm budget and facilities are shown.
2. Build a security lane and confirm the budget drops and the lane count rises.
3. Start, pause, advance and reset; confirm the clock, map counts and metrics change and
   reset clears the run.
4. Stop the backend and confirm an error banner appears; restart it and confirm the UI
   reconnects and reloads a consistent snapshot.

The browser UI was not driven by an automated browser in this milestone; only the API,
the build/typecheck and the HTTP smoke test were executed.

## Limitations

- Playback is one pre-computed deterministic window, not a continuously running live
  simulation.
- No persistence, authentication, multiplayer, save games or deployment.
- The map is a schematic terminal, not a CAD layout; units are arranged by type.
- Passenger dots are grouped stage counts from real timestamp queries, not individual
  moving avatars.
- Construction affects the next run only; costs are not accrued during playback.
- No optimisation recommendations (Milestone 7) and no automated plan acceptance.
