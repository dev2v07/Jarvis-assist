"""System/health API router."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from fastapi import APIRouter

from health import system_health

router = APIRouter()


def backend_identity() -> dict:
    """Who is answering on this port (A24-004).

    The launcher compares these fields before reusing an already running
    backend, so a stale/foreign process (other checkout, other Python, other
    data home) is no longer silently adopted.  No secrets are included.
    """
    from config import DATA_HOME, FROZEN_RUNTIME, STATE_DB_PATH

    return {
        "service": "jarvis-backend",
        "pid": os.getpid(),
        "frozen": bool(FROZEN_RUNTIME),
        "backend_root": str(Path(__file__).resolve().parents[2]),
        "data_home": str(Path(DATA_HOME).resolve()),
        "state_db": str(Path(STATE_DB_PATH).resolve()),
        "python": sys.version.split()[0],
    }


@router.get("/health")
def health():
    # system_health already returns CPU/RAM/disk/ollama status.
    status = system_health()
    status["backend"] = backend_identity()
    return status
