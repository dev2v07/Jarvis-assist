"""Plugins and Figma (MCP) integration endpoints for the composer menu."""

from __future__ import annotations

import asyncio
import time

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel


class PluginToggle(BaseModel):
    enabled: bool


class HomeAddress(BaseModel):
    address: str = ""


def create_integrations_router(*, plugins=None, figma=None):
    router = APIRouter()

    def _plugins():
        if plugins is not None:
            return plugins
        from services.plugin_service import PLUGINS

        return PLUGINS

    def _figma():
        if figma is not None:
            return figma
        from services.figma_mcp_service import FIGMA

        return FIGMA

    @router.get("/plugins")
    async def list_plugins():
        service = _plugins()
        return {"plugins": await asyncio.to_thread(service.list_plugins), "folder": str(service.plugins_dir)}

    @router.post("/plugins/{plugin_id}/enabled")
    async def set_plugin_enabled(plugin_id: str, body: PluginToggle):
        result = await asyncio.to_thread(_plugins().set_enabled, plugin_id, body.enabled)
        if result is None:
            raise HTTPException(status_code=404, detail="Плагин не найден")
        return result

    # -- reminders ------------------------------------------------------------
    fired_log: list[dict] = []

    def _reminders():
        from services.reminder_service import REMINDERS

        return REMINDERS

    def _remember_fired(reminder):
        fired_log.append({"id": reminder.id, "text": reminder.text, "due": reminder.due, "at": time.time()})
        del fired_log[:-50]

    reminders = _reminders()
    reminders.add_notifier(_remember_fired)
    reminders.start_scheduler()

    @router.get("/reminders")
    async def list_reminders():
        return {"reminders": [r.__dict__ for r in await asyncio.to_thread(_reminders().pending)]}

    @router.get("/reminders/fired")
    async def fired_reminders(since: float = 0.0):
        """Reminders that became due after `since` (unix time) — for UI notifications."""
        return {"fired": [item for item in fired_log if item["at"] > since], "now": time.time()}

    @router.get("/ui/events")
    async def ui_events(since: float = 0.0):
        """UI actions requested by command services (e.g. GAME MODE on/off)."""
        from services.ui_events import since as events_since

        return {"events": events_since(since), "now": time.time()}

    # -- home address (optional, start point for map routes) --------------------
    @router.get("/settings/home-address")
    async def get_home_address():
        from services.user_location import get_home_address as read

        return {"address": await asyncio.to_thread(read)}

    @router.post("/settings/home-address")
    async def set_home_address(body: HomeAddress):
        """Save the address and report what the map found, so the user can check it."""
        from services.geo_service import GEO
        from services.user_location import set_home_address as save

        address = await asyncio.to_thread(save, body.address)
        if not address:
            return {"address": "", "found": None}
        place = await asyncio.to_thread(GEO.locate, address)
        return {"address": address, "found": place.name if place else None}

    @router.get("/figma/status")
    async def figma_status():
        status = await asyncio.to_thread(_figma().status)
        return status.as_dict()

    return router
