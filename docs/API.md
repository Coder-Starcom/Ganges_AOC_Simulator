# Research API

Base URL in development: `http://127.0.0.1:8000`. Interactive schema:
`/docs` (OpenAPI). The API is unauthenticated and intended for a single research
deployment.

The routes below are the workstation's API. The retired game-session endpoints
(`/api/games`, `/api/scenarios`, `/ws/games/*`, `/ideal`) no longer exist.

## Health and static hosting

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Liveness check, `{"status": "ok"}`. |
| GET | `/` | Built frontend when `frontend/dist` exists; otherwise 404. |

`GET /` on an API-only deployment returns `404 {"detail":"Not Found"}`. This is
expected. Use `/api/health` for health checks.

## Research endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/research/scenarios` | Scenario summaries derived from `data/scenarios/`. |
| GET | `/api/research/scenarios/{id}` | Scenario detail: airport, window, demand, facilities and flights. |
| GET | `/api/research/catalog` | Facility catalogue used by the optimiser and inventory views. |
| GET | `/api/research/runs` | Completed research runs, newest first. |
| POST | `/api/research/runs` | Run the engine and persist the result. Body below. Returns `201`. |
| GET | `/api/research/runs/{id}` | Stored run summary and KPI payload. |
| GET | `/api/research/runs/{id}/twin` | Twin payload: layout, facility intervals, aircraft, agent tracks, series and events. Gzip when accepted. |
| GET | `/api/research/runs/{id}/export?format=json\|csv` | Export the run's tables. |
| GET | `/api/research/experiments` | Committed experiment artefacts under `research/experiments/results/`. |
| GET | `/api/research/experiments/{id}` | Aggregated experiment result, policies and metadata. |
| GET | `/api/research/experiments/{id}/export?format=json\|csv` | Export experiment tables. |
| GET | `/api/research/optimisations` | Persisted optimisation jobs, newest first. |
| POST | `/api/research/optimisations` | Submit a background job. Returns `202`. |
| GET | `/api/research/optimisations/{job}` | Job status, elapsed time, error or result. |
| POST | `/api/research/optimisations/{job}/materialise` | Create a replayable run from a completed plan. Returns `201`. |

All errors use `{"detail": "..."}`. Unknown ids return `404`; invalid
configuration returns `400`/`422`; infeasible or incomplete operations return
`409`/`422`.

### Creating a run

```json
{
  "scenario_id": "ideal_morning",
  "label": "Baseline morning",
  "seed": 731,
  "demand_intensity": 1.0,
  "starting_capital_inr": 30000000,
  "facility_units": {"check_in_counter": 3, "security_lane": 1, "gate": 5},
  "check_in_cv": 0.35,
  "security_cv": 0.3
}
```

All fields except `scenario_id` are optional; omitted values come from the
scenario. Seeds are reproducible. The response is the stored summary. Identical
effective configurations share a content-addressed run id and do not create
duplicate artefacts.

### Optimisation request

```json
{
  "scenario_id": "flight_bottleneck",
  "seed": 202,
  "budget_override": 20000000,
  "beam_width": 2,
  "max_depth": 4,
  "search_seed": 202,
  "evaluation_seeds": [202, 203, 204]
}
```

Defaults: `beam_width=2` (1–3), `max_depth=6` (0–8), evaluation seeds are the
scenario seed and the next two. The objective uses wait, operating cost, capital
charge and penalties; all monetary weights are synthetic. Jobs run in one
background worker and do not stream progress; `progress` is `null`.

Materialising a plan re-evaluates it through the engine and writes a new run. It
never mutates an existing run or the stored job.

## Twin payload semantics

- `meta.positions_are_derived` is `true`; coordinates and walk paths are
  presentation estimates between recorded phase timestamps, not surveyed or
  sensor data.
- `meta.not_modelled` lists unmodelled processes (runway, baggage, immigration).
  Clients must not render them.
- Agent tracks are ordered by timestamp. The UI interpolates between samples and
  never extrapolates beyond a track.
- `queue_rank` is the passenger's FIFO rank at that timestamp. `channel` and
  `gate` are engine assignments.
- Aircraft appear only while their gate allocation covers the timestamp.
- Counts in inspector/series/KPIs are exact. 3D glyphs may aggregate passengers
  for rendering; metrics never use the aggregated count.
- The payload is derived from one completed batch run and marked replay-only.

## Persistence

Run summaries and twins are stored as JSON under
`data/processed/research_runs/`; completed optimisation jobs under
`data/processed/optimisation_runs/`. Queued/running/failed jobs exist only in
memory. On Render's ephemeral filesystem these files disappear on sleep, restart
or redeploy. There is no database, authentication or cross-worker coordination.

## CORS and deployment

`CORS_ORIGINS` is a comma-separated allow-list; bare hosts are normalised to
`https://`. Local defaults cover ports 5173 and 8000. In split deployments the
frontend must be built with `VITE_API_BASE` set to this API's origin; otherwise
relative `/api` calls hit the static host's SPA rewrite and return HTML. See
[`DEPLOYMENT.md`](DEPLOYMENT.md).
