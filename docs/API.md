# Game API (Milestone 6)

Base URL in development: `http://127.0.0.1:8000`. Interactive docs are available at
`/docs` (OpenAPI). The API is intentionally small, unauthenticated and single-player.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Liveness check. |
| GET | `/api/scenarios` | Playable scenario summaries (six scenarios, including `ideal_morning`). |
| GET | `/ideal` | Serves the SPA entry for the story briefing when the frontend is built. |
| POST | `/api/games` | Create an in-memory game. Body: `{"scenario_id": "flight_normal"}`. Returns 201 + snapshot. |
| GET | `/api/games/{game_id}` | Current snapshot. |
| GET | `/api/games/{game_id}/snapshot` | Alias used by polling clients. |
| POST | `/api/games/{game_id}/actions/preview` | Dry-run a construction. Body: `{"facility_type": "security_lane", "units": 1}`. |
| POST | `/api/games/{game_id}/construct` | Construct facilities. Same body. Returns the new snapshot. |
| POST | `/api/games/{game_id}/upgrade` | Upgrade one unit. Body: `{"facility_id": "SECURITY-01"}`. |
| POST | `/api/games/{game_id}/simulate` | `{"action": "start"\|"pause"\|"resume"\|"advance"\|"reset", "minutes": 30}`. |
| WS | `/ws/games/{game_id}` | Sends the current snapshot immediately, then a snapshot after each accepted action. |

## Request validation

- Unknown scenario, unknown facility type, unknown game, invalid upgrade target and
  unknown state transitions return `400` (or `404` for an unknown game) with
  `{"detail": "..."}`.
- Malformed bodies and out-of-range numbers are rejected by Pydantic with `422`.
- Invalid actions never mutate infrastructure, budget or run results.

## Snapshot shape

```json
{
  "game_id": "…",
  "scenario": {"id", "name", "description", "airport_code", "airport_name", "start_time", "duration_hours"},
  "status": "ready | running | paused | completed",
  "clock_minutes": 0,
  "economy": {"currency", "starting_capital", "capital_spent", "operating_cost_accrued", "available_budget"},
  "facilities": [{"facility_type", "display_name", "units", "facility_ids", "capacity", "capacity_unit", "operating_cost_per_hour", "upgrade_supported", "upgrade_cost"}],
  "catalog": [{"facility_type", "display_name", "description", "capacity_per_unit", "capacity_unit", "construction_cost_per_unit", "operating_cost_per_hour_per_unit", "max_units", "upgrade_supported", "upgrade_cost"}],
  "metrics": null,
  "bottleneck": null,
  "playback": {"arrived", "post_security", "boarded", "in_processing"},
  "baseline": {"economy", "capacity_by_type", "facilities"},
  "actions_log": []
}
```

After `start`, `metrics` contains the measured flow summary (passenger counts, waits,
queues, facility utilisation, waiting area), flight/gate/boarding summary and the
flow/boarding fingerprints. `bottleneck` contains `{area, reason, metric, value}`.
`playback` counts come from recorded timestamps up to `clock_minutes`.

`GET /api/scenarios` returns `[{id, name, description, airport_code,
duration_hours, starting_capital_inr, initial_facilities, flights}]`. The last three fields
were added for the `/ideal` briefing: `initial_facilities` is a list of
`{facility_type, units}`, and `flights` is a list of
`{flight_id, destination, scheduled_departure, seat_capacity}`. Clients that only need the
original summary fields can ignore them.

Preview returns:

```json
{
  "valid": true,
  "error": null,
  "facility_type": "security_lane",
  "units": 1,
  "capex": 1500000.0,
  "available_budget": 30000000.0,
  "available_budget_after": 28500000.0,
  "operating_cost_per_hour_after": 30100.0
}
```

For an infeasible action `valid` is `false`, `error` explains why, and no state changes.

## WebSocket and reconnects

The server sends a complete snapshot on connect. A reconnecting client therefore does not
need to replay missed events. Updates are also available through `GET .../snapshot`;
the frontend polls as a fallback if the socket cannot connect.

## Simulation controls

- `start`: computes a run for the current infrastructure (if needed) and begins playback
  at minute 0. Rejects a second start while running or paused.
- `pause` / `resume`: only valid in the matching state.
- `advance`: only while running; adds 1–480 minutes, clamped to the scenario horizon;
  reaching the horizon sets `completed`.
- `reset`: restores the scenario's initial facilities/budget, clears metrics and returns
  to `ready`.

## Known API limitations

- In-memory sessions only; no persistence, authentication or rate limiting.
- One process only; sessions are not shared between workers.
- Simulation compute blocks a worker thread per start (a few seconds for these
  scenarios); it is offloaded from the event loop but not queued globally.

## Research workstation API

These routes are additive under `/api/research`. They read the same engine and do
not modify game sessions. Successful twin responses are gzip-compressed when the
client advertises `Accept-Encoding: gzip`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/research/scenarios` | Scenario summaries derived from the engine scenario files. |
| GET | `/api/research/scenarios/{id}` | Scenario detail: airport, window, demand, facilities and flights. |
| GET | `/api/research/catalog` | Facility catalogue used by the optimiser and inventory views. |
| GET | `/api/research/runs` | Completed research runs, newest first. |
| POST | `/api/research/runs` | Run the engine and persist the result. Body: `{"scenario_id", "label"?, "seed"?, "demand_override"?}`. Returns `201`. |
| GET | `/api/research/runs/{id}` | Stored run summary and KPI payload. |
| GET | `/api/research/runs/{id}/twin` | Twin payload: scenario, layout, facility intervals, aircraft, agent tracks, series and events. |
| GET | `/api/research/runs/{id}/export?format=json\|csv` | Download the run's tables for external analysis. |
| GET | `/api/research/experiments` | Committed experiment artefacts discovered under `research/experiments/results/`. |
| GET | `/api/research/experiments/{id}` | Aggregated experiment result, policies and metadata. |
| GET | `/api/research/experiments/{id}/export?format=json\|csv` | Export experiment tables. |
| POST | `/api/research/optimisations` | Submit a background optimisation. Body: `{"scenario_id", "budget_override"?, "seed"?, "beam_width"?, "max_depth"?, "evaluation_seeds"?}`. Returns `202`. |
| GET | `/api/research/optimisations` | Persisted jobs, newest first. |
| GET | `/api/research/optimisations/{job}` | Job status, elapsed time, error or result. |
| POST | `/api/research/optimisations/{job}/materialise` | Create a new replayable run from a completed job's plan. Returns `201`. |

### Twin payload semantics

- `meta.positions_are_derived` is `true`; positions are presentation estimates
  between recorded phase timestamps, not sensor or surveyed coordinates.
- `meta.not_modelled` lists processes the engine does not simulate (runway,
  baggage, immigration). Clients must not render them.
- Agent tracks are ordered by timestamp; the UI interpolates between adjacent
  samples and never extrapolates beyond a track.
- `queue_rank` is the passenger's FIFO rank at that timestamp. `channel` and
  `gate` come from engine assignments.
- Aircraft appear only while their gate allocation interval covers the requested
  timestamp.
- Series and KPI totals are recomputed from recorded states. Counts reported by
  the inspector are exact; 3D glyphs may group passengers for rendering.
- The payload is cached per run and content-addressed by the run fingerprint.

### Optimisation jobs

Jobs run in one background worker, so they are serialised. The solver does not
stream partial progress; `progress` is intentionally `null` and clients display
elapsed time instead. A failed job returns `status: "failed"` with `error`.
Materialising a plan never mutates an existing run: it re-evaluates the plan and
creates a new run with its own fingerprint.
