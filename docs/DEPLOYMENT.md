# Render Deployment

This document describes the current two-service Render topology for the research
workstation and how to verify it. Deployment requires repository-owner approval;
nothing in this document authorises a production change.

For the full application guide see
[`RESEARCH_WORKSTATION.md`](RESEARCH_WORKSTATION.md).

## Topology

| Service | Type | Role |
|---|---|---|
| `ganges-airport-api` | Python web service | FastAPI, engine execution, persisted runs/jobs, `/api/health` |
| `ganges-airport-web` | Static site | Built React workstation; SPA routing only |

Observed hostnames:

- Frontend: `https://ganges-airport-web.onrender.com`
- API: `https://ganges-airport-api.onrender.com`

The services are separate origins. The frontend must be built with
`VITE_API_BASE` pointing at the API origin; it cannot discover the API from the
static host.

## Required configuration

| Service | Variable | Value | When |
|---|---|---|---|
| API | `CORS_ORIGINS` | Exact frontend origin, comma-separated if several | Runtime |
| API | `PYTHON_VERSION` | `3.12.9` | Build/runtime |
| Static site | `VITE_API_BASE` | `https://ganges-airport-api.onrender.com` | **Build time** |
| Static site | `NODE_VERSION` | `20.18.0` | Build |

`VITE_API_BASE` is inlined by Vite. Changing it requires a new static-site build;
editing the variable alone does not alter an existing bundle. Never put secrets in
`VITE_*` variables.

## Why the API base is required

`render.yaml` rewrites `/*` to `/index.html` so client-side routes survive a
refresh. That rewrite also applies to `/api/...` on the static host. A request to
`https://ganges-airport-web.onrender.com/api/health` therefore returns
`200 text/html` (the SPA document), not JSON.

The API root `https://ganges-airport-api.onrender.com/` returns
`404 {"detail":"Not Found"}`. That is expected: the API has no root route. The
health endpoint is `/api/health`.

If the frontend bundle contains no API origin, every relative `/api` call hits the
static host, the dashboard shows **API offline**, and workspaces report
`Unexpected token '<', "<!doctype "...`. Fix by rebuilding with `VITE_API_BASE`
set correctly. The client now also reports a non-JSON response explicitly.

A regression fix for this failure is in commit `aceff89`; it does not change
production by itself. The static site must be rebuilt/redeployed for the fix to
reach users, and the deployed dashboard is not considered verified until that
happens.

## Deploying or updating (manual, owner approval)

1. Push the repository to the remote connected to Render.
2. Confirm both services exist from the Blueprint in `render.yaml`.
3. Set the API `CORS_ORIGINS` to the exact frontend origin.
4. Set the static site `VITE_API_BASE` to the API origin.
5. Trigger a new static-site build after changing `VITE_API_BASE`.
6. Run the verification below against the new deployment.

Do not change production settings or deploy as part of routine code work without
explicit approval.

## Verification checklist

Direct API:

```bash
curl -i https://ganges-airport-api.onrender.com/api/health
# expect: 200, Content-Type: application/json, {"status":"ok"}

curl -i https://ganges-airport-api.onrender.com/api/research/scenarios
# expect: 200, application/json
```

CORS preflight from the frontend origin:

```bash
curl -i -X OPTIONS https://ganges-airport-api.onrender.com/api/health \
  -H 'Origin: https://ganges-airport-web.onrender.com' \
  -H 'Access-Control-Request-Method: GET'
# expect: access-control-allow-origin: https://ganges-airport-web.onrender.com
```

Static-host diagnosis (before the fix this returns HTML):

```bash
curl -i https://ganges-airport-web.onrender.com/api/health
# with corrected build, the client must not call this path; a direct request
# still returns index.html because of the SPA rewrite.
```

Browser verification:

1. Open the frontend and check the header says **API connected**.
2. Open **Scenarios and runs**; the catalogue and run form must load.
3. Open **Operational optimisation**; persisted jobs or the empty state must load.
4. Open **Overview**; KPIs, charts and the twin must load without **API offline**.
5. In DevTools → Network, confirm `/api/...` requests go to the API origin and
   return `application/json` with 2xx status.

## Persistence and free-tier behaviour

- No persistent disk is configured.
- Runs and twin payloads live under `data/processed/research_runs/`; completed
  optimisation jobs under `data/processed/optimisation_runs/`.
- These files are lost on sleep, restart or redeploy. No database is in use.
- Queued and running jobs exist only in process memory.
- Free services cold-start after inactivity; the first request can take tens of
  seconds.
- Sessions are not shared across workers; do not enable autoscaling.

## Security and limitations

- No authentication, rate limiting or database credentials are configured.
- The research API is read/write: creating runs and materialising plans writes
  files.
- The retired game routes and `/ideal` page are not part of this deployment.
- The public deployment is a research demo, not an operational service.
