"""Database configuration and connection helpers.

This module is the single place where the project loads ``.env`` and reads
``DATABASE_URL``.  Simulation code must not import this module: the simulator is
deliberately independent of the database and the frontend.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]

# Loading is idempotent and never overwrites variables already set by the shell.
load_dotenv(PROJECT_ROOT / ".env")


def get_database_url() -> str | None:
    """Return the configured PostgreSQL URI, or ``None`` when it is not set."""
    return os.getenv("DATABASE_URL")


def require_database_url() -> str:
    """Return the configured PostgreSQL URI or raise a clear configuration error."""
    url = get_database_url()
    if not url:
        raise EnvironmentError(
            "CRITICAL CONFIGURATION FAULT: the 'DATABASE_URL' environment variable "
            "is unassigned. Database operations were aborted to safeguard credentials."
        )
    return url
