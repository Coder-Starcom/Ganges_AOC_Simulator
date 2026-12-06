"""FastAPI surface for the Ganges AOC research workstation.

Run locally:
    .venv/Scripts/python.exe -m uvicorn api.app:app --reload --port 8000

Simulation, persistence and validation live in the engine and research service;
this module only mounts routes, CORS and the built frontend.
"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles

from api.research import research_error_handler, router as research_router
from research.dashboard import ResearchError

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
    title="Ganges AOC Research API",
    version="0.8.0",
    description=(
        "Airport operations research API and 3D digital-twin payloads over the "
        "Python simulation engine."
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

app.add_exception_handler(ResearchError, research_error_handler)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


if FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")
