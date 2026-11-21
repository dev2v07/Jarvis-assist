"""System/health API router."""

from __future__ import annotations

from fastapi import APIRouter

from health import system_health

router = APIRouter()


@router.get("/health")
def health():
    # system_health already returns CPU/RAM/disk/ollama status.
    return system_health()
