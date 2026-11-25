"""Backup and optional-device API router."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException


def create_devices_router(*, backup_agent, backup_data, device_capabilities, upload_dir):
    router = APIRouter()

    @router.get("/backups/status")
    def backups_status():
        return backup_agent.status()

    @router.post("/backups/run")
    async def backups_run():
        """Run a backup off the event loop; intended for an explicit user action."""

        try:
            path = await asyncio.to_thread(backup_data, backup_agent.sources, backup_agent.backup_root, True)
        except Exception as exc:
            # Report the failed backup instead of a bare 500 and keep the
            # reason in /backups/status.
            backup_agent._last_error = f"{type(exc).__name__}: {str(exc)[:200]}"
            raise HTTPException(status_code=500, detail="Резервная копия не создана: " + backup_agent._last_error)
        backup_agent._last_backup = path
        backup_agent._last_error = None
        return {"path": path, "status": "completed"}

    @router.get("/devices/capabilities")
    def device_capability_status(probe: bool = False):
        """Return real optional-device availability without starting heavy workers."""

        return device_capabilities.snapshot(probe=probe)

    @router.post("/devices/camera/snapshot")
    async def device_camera_snapshot(index: int = 0):
        """Capture one camera frame on demand; no persistent video worker is created."""

        result = await device_capabilities.capture_camera(index, upload_dir)
        return result

    return router
