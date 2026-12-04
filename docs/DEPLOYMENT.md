# Deployment Readiness and Render Setup

This document records what was inspected, what was changed for deployment, how to deploy
on Render, and what is still unverified. **The application has not been deployed.** No
public URL exists and no endpoint below has been tested against Render.

## 1. Readiness findings (inspected before changes)

| Area | Finding |
|---|---|
| Frontend | Vite + React + TypeScript + PixiJS. `npm run build` runs `tsc --noEmit && vite build` and writes `frontend/dist`. |
| Frontend API discovery | `frontend/src/api.ts` reads `VITE_API_BASE` at build time and falls back to same-origin. WebSocket URL derives from `VITE_WS_BASE` or the page host. |
| Local dev routing | Vite dev server proxies `/api` and `/ws` to `http://127.0.0.1:8000`. |
| Backend | FastAPI app in `api/app.py`; run with `uvicorn api.app:app`. |
| Static serving | If `frontend/dist` exists, FastAPI mounts it at `/`; otherwise it serves API routes only. |
| Health check | `GET /api/health` returns `{"status": "ok"}`. |
| State | All game sessions live in the `GameSessionManager` in process memory. No database, no file writes, no cross-worker sharing. |
| WebSocket | `GET /ws/games/{id}` is used for live snapshots; the UI also polls `GET /snapshot`, and a WebSocket connection sends a full snapshot immediately. |
| Filesystem assumptions | The engine loads committed files under `data/` relative to the repository root, not the working directory. No developer-only paths were found. |
| CORS | **Previously hardcoded to localhost.** Changed to an environment-driven allow-list. |
| Secrets | `.env` is ignored and untracked; no credentials are required by the new app yet. |
| Render config | None existed before this milestone. |
| Existing old service | The legacy Streamlit deployment has not been identified or touched. |

## 2. Changes made for deployment

- `api/app.py`: `CORS_ORIGINS` is read from the environment as a comma-separated list.
  Bare hosts are normalised to `https://`. Local defaults apply when it is unset, so local
  development is unchanged.
- `frontend/src/api.ts`: `VITE_API_BASE` accepts either a full origin or a bare host
  (normalised to `https://`). The WebSocket URL is derived from that base when
  `VITE_WS_BASE` is absent.
- `render.yaml`: Blueprint for one Python web service and one static site.
- `frontend/.env.example`: documents the two frontend variables.
- `tests/api/test_cors.py`: covers default, configured, blank and empty CORS values.

## 3. Architecture on Render

1. **`ganges-airport-web`** — Render Static Site.
   - Root directory: `frontend`
   - Build: `npm ci && npm run build`
   - Publish path: `./dist`
   - Rewrite `/*` to `/index.html` so client-side routes (`/`, `/ideal`) resolve on direct
     navigation and refresh.
   - Build-time variable: `VITE_API_BASE=https://<backend-host>`.
2. **`ganges-airport-api`** — Render Web Service.
   - Runtime: Python 3.12
   - Build: `pip install -r requirements.txt`
   - Start: `uvicorn api.app:app --host 0.0.0.0 --port $PORT`
   - Health check: `/api/health`
   - Runtime variable: `CORS_ORIGINS=https://<frontend-host>`.
3. **Neon PostgreSQL** — not used by the current application. No `DATABASE_URL` is set on
   Render and no database connection is made.

### Environment variables

| Service | Variable | Value | When |
|---|---|---|---|
| API | `CORS_ORIGINS` | Exact frontend origin, comma-separated for several | Runtime |
| API | `PYTHON_VERSION` | `3.12.9` | Build/runtime |
| Static site | `VITE_API_BASE` | Backend origin, e.g. `https://ganges-airport-api.onrender.com` | Build |
| Static site | `VITE_WS_BASE` | Optional; only if the WebSocket host differs from the API host | Build |
| Static site | `NODE_VERSION` | `20.18.0` | Build |

No secret values belong in either frontend variable. `DATABASE_URL` must never be added
to the static site.

## 4. Deploy steps (manual, requires the repository owner)

1. Push the repository to the Git remote connected to Render.
2. In Render, **New → Blueprint**, select the repository. Render reads `render.yaml` and
   creates both free services.
3. Note the generated hostnames. Set:
   - API `CORS_ORIGINS` to the static site origin (with `https://`).
   - Static site `VITE_API_BASE` to the API origin (with `https://`).
4. Trigger a new static-site deploy after setting `VITE_API_BASE`; Vite inlines it at build
   time, so it does not take effect on a running build.
5. Verify with the checks in section 6.

The services are named `ganges-airport-api` and `ganges-airport-web` in the Blueprint, so
their URLs are normally `https://ganges-airport-api.onrender.com` and
`https://ganges-airport-web.onrender.com`. If those names are taken, Render appends a
suffix; use the actual dashboard URLs.

## 5. Free-tier behaviour

- **Sleep:** free web services spin down after inactivity. The first request after sleep
  waits for a cold start (tens of seconds). The UI shows an explicit "Cannot reach the game
  API" message if the request fails; retrying after the service wakes works.
- **Ephemeral filesystem:** nothing durable is written. A redeploy or restart loses all
  sessions.
- **In-memory sessions:** a sleeping or restarted backend invalidates existing game IDs.
  Guests should create a new game. This is acceptable for the guest-first demo and is why
  persistence is a separate, unapproved milestone.
- **Single instance:** sessions are not shared across instances. Do not enable autoscaling
  or multiple workers without adding persistence or sticky sessions.
- **WebSockets:** supported, but a sleeping service closes them. The client sends a fresh
  snapshot request on reconnect and polling remains available.
- **No persistent disk** is configured or needed. Adding one would not make sessions
  shareable across instances.

## 6. Verification checklist after deployment

1. `GET https://<api-host>/api/health` returns HTTP 200 and `{"status":"ok"}`.
2. `GET https://<web-host>/` returns the built app.
3. `GET https://<web-host>/ideal` returns the app and refreshes on `/ideal` without a 404.
4. Browser console shows no CORS errors.
5. Creating a game, constructing a facility, starting the simulation and advancing the
   clock all work, and network requests target the API host.
6. On `/ideal`, **Take the operations desk** launches `ideal_morning` and **Start
   simulation** reaches the running state.
7. A WebSocket connection to `wss://<api-host>/ws/games/<id>` receives a snapshot.
8. Stopping the API (or waiting for sleep) produces a clear UI error rather than a silent
   failure, and recovery works after the service wakes.
9. `git status` is clean and no `.env` or credential is tracked.

## 7. Local verification performed (not Render)

- `npm run build` succeeds and writes `frontend/dist`.
- `python -m pytest -q` → 356 passed.
- The API is started locally with `CORS_ORIGINS` set to a test origin; health, CORS
  preflight, game creation, construction and simulation are exercised.
- The backend serves the built frontend at `/` and `/ideal` when `frontend/dist` exists.
- `scripts/smoke_game.py` passes against the local server.
- Headless Chrome against the local server: `/ideal` renders, **Take the operations desk**
  switches the scenario to `ideal_morning`, **Start simulation** reaches the running state
  with a live WebSocket, and reloading `/ideal` renders the briefing again.

These checks establish local readiness only. They do not prove that Render will build or
run the services, and no deployment success is claimed.

## 8. Current deployment status

**Not deployed.** A Render CLI is not installed, no `RENDER_API_KEY`/`RENDER_TOKEN` is
present, and no Render service is configured from this environment. There is no public URL
to report. Creating the Blueprint must be done from the owner's Render dashboard using the
steps above.

## 9. Retiring the old Streamlit service

No old Streamlit URL or Render service name exists in the repository, and Render cannot be
queried from this environment, so the old service could not be identified or verified. It
has not been modified, disabled or deleted.

To identify and retire it once the new app is live:

1. In the Render dashboard, open **Services** and find the service whose start command is
   `streamlit run app.py` (or whose repository is this project and whose runtime is
   Python/Streamlit). Note its exact name and URL.
2. Confirm the new frontend and API are live and the `/ideal` and normal game flows pass
   the checklist in section 6.
3. In that service's **Settings**, choose **Suspend** first (reversible), then verify the
   new app is unaffected.
4. Only after suspension is confirmed, delete the old service. Do not delete the
   `legacy/aoc/` source directory.

Because the new app does not reproduce the legacy airline P&L, IROPS and route-network
dashboards, confirm those are no longer required before permanent deletion.

## 10. Neon

The application does not connect to Neon. Do not add `DATABASE_URL` to either Render
service for this milestone. The Neon connection string was exposed in an earlier session;
**rotate the database password in the Neon console before attaching it to Render**, then
update the ignored local `.env` and the Render environment variable. Never commit or paste
the new value into documentation, logs or the frontend.
