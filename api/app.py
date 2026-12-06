"""FastAPI surface for the Ganges Airport game.

Run locally:
    .venv/Scripts/python.exe -m uvicorn api.app:app --reload --port 8000

The API is a thin adapter: all simulation, construction and validation logic is
delegated to the Python engine. Sessions are in memory (single-player prototype,
no authentication or persistence).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from api.research import research_error_handler, router as research_router
from api.sessions import GameError, GameSessionManager
from research.dashboard import ResearchError
from simulation.infrastructure.facilities import FacilityType, InfrastructureError

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"

DEFAULT_CORS_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
)


def _normalise_origin(value: str) -> str:
    """Accept a full origin or a bare host; Render supplies bare hosts."""
    value = value.strip().rstrip("/")
    if not value:
        return ""
    if "://" not in value:
        value = f"https://{value}"
    return value


def cors_origins() -> list[str]:
    """CORS allow-list from ``CORS_ORIGINS`` (comma separated) or local defaults."""
    raw = os.getenv("CORS_ORIGINS")
    if not raw:
        return list(DEFAULT_CORS_ORIGINS)
    origins = [_normalise_origin(part) for part in raw.split(",")]
    return [origin for origin in origins if origin] or list(DEFAULT_CORS_ORIGINS)


app = FastAPI(
    title="Ganges Airport API",
    version="0.7.0",
    description=(
        "Airport operations research API and 3D digital-twin payloads over the "
        "Python simulation engine, plus the legacy game-session endpoints."
    ),
)
app.add_middleware(GZipMiddleware, minimum_size=1024)
app.include_router(research_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

manager = GameSessionManager()


@app.exception_handler(GameError)
async def game_error_handler(_request, exc: GameError):
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})


@app.exception_handler(InfrastructureError)
async def infrastructure_error_handler(_request, exc: InfrastructureError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


app.add_exception_handler(ResearchError, research_error_handler)


class CreateGameRequest(BaseModel):
    scenario_id: str = "flight_normal"


class ConstructRequest(BaseModel):
    facility_type: str
    units: int = Field(default=1, ge=1, le=20)


class PreviewRequest(ConstructRequest):
    pass


class UpgradeRequest(BaseModel):
    facility_id: str = Field(min_length=1)


class SimulateRequest(BaseModel):
    action: Literal["start", "pause", "resume", "advance", "reset"]
    minutes: int = Field(default=15, ge=1, le=480)


def _facility_type(value: str) -> FacilityType:
    try:
        return FacilityType(value)
    except ValueError as exc:
        allowed = ", ".join(item.value for item in FacilityType)
        raise GameError(f"unknown facility type {value!r}; expected one of: {allowed}") from exc


async def _snapshot_and_broadcast(game_id: str) -> dict:
    snapshot = manager.snapshot(game_id)
    await manager.broadcast(game_id, snapshot)
    return snapshot


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/scenarios")
def scenarios() -> list[dict]:
    return manager.list_scenarios()


@app.post("/api/games", status_code=201)
def create_game(payload: CreateGameRequest) -> dict:
    session = manager.create(payload.scenario_id)
    return session.snapshot()


@app.get("/api/games/{game_id}")
def get_game(game_id: str) -> dict:
    return manager.snapshot(game_id)


@app.get("/api/games/{game_id}/snapshot")
def get_snapshot(game_id: str) -> dict:
    return manager.snapshot(game_id)


@app.post("/api/games/{game_id}/actions/preview")
def preview_action(game_id: str, payload: PreviewRequest) -> dict:
    session = manager.get(game_id)
    return session.preview_construct(_facility_type(payload.facility_type), payload.units)


@app.post("/api/games/{game_id}/construct")
async def construct(game_id: str, payload: ConstructRequest) -> dict:
    session = manager.get(game_id)
    await run_in_threadpool(
        session.construct, _facility_type(payload.facility_type), payload.units
    )
    return await _snapshot_and_broadcast(game_id)


@app.post("/api/games/{game_id}/upgrade")
async def upgrade(game_id: str, payload: UpgradeRequest) -> dict:
    session = manager.get(game_id)
    await run_in_threadpool(session.upgrade, payload.facility_id)
    return await _snapshot_and_broadcast(game_id)


@app.post("/api/games/{game_id}/simulate")
async def simulate(game_id: str, payload: SimulateRequest) -> dict:
    session = manager.get(game_id)
    await run_in_threadpool(session.simulate, payload.action, payload.minutes)
    return await _snapshot_and_broadcast(game_id)


@app.websocket("/ws/games/{game_id}")
async def game_updates(websocket: WebSocket, game_id: str) -> None:
    try:
        manager.get(game_id)
    except GameError:
        await websocket.close(code=4404)
        return
    await websocket.accept()
    queue = manager.subscribe(game_id)
    try:
        # Always send a consistent current snapshot first; reconnecting clients
        # never depend on an event that fired while they were disconnected.
        await websocket.send_json(manager.snapshot(game_id))
        while True:
            snapshot = await queue.get()
            await websocket.send_json(snapshot)
    except WebSocketDisconnect:
        pass
    finally:
        manager.unsubscribe(game_id, queue)


@app.get("/ideal", include_in_schema=False)
def ideal_story_page() -> FileResponse:
    """Serve the SPA entry for direct navigation to the story route."""
    index = FRONTEND_DIST / "index.html"
    if not index.is_file():
        raise HTTPException(status_code=404, detail="frontend build not found")
    return FileResponse(index)


if FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")
