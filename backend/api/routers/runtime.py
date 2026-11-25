"""Commands and runtime event API router."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field


class RuntimeContextRequest(BaseModel):
    session_id: str
    client: str = ""
    platform: str = ""
    mode: str = ""
    locale: str = ""
    metadata: dict = Field(default_factory=dict)


class RuntimeEventRequest(BaseModel):
    event_type: str
    source: str
    request_id: str | None = None
    payload: dict = Field(default_factory=dict)


def create_runtime_router(
    *,
    filesystem_service,
    application_service,
    active_chat_tasks,
    runtime_registry,
):
    router = APIRouter()

    @router.get("/commands/catalog")
    def commands_catalog():
        from computer_control import COMMANDS

        return {
            "commands": [
                {"intent": intent, "phrases": list(phrases or [])}
                for intent, phrases in COMMANDS.items()
            ],
            "source": "backend/voice_engine/commands.yaml",
        }

    @router.post("/commands/index")
    def commands_index(max_entries: int = 12000):
        count = filesystem_service.scan(max_entries=max(100, min(int(max_entries), 50000)))
        return {"ok": True, "indexed": count, "database": str(filesystem_service.db_path)}

    @router.get("/commands/applications")
    def commands_applications(refresh: bool = False):
        apps = application_service.discover() if refresh else application_service.apps
        return {"applications": apps, "path": str(application_service.path)}

    @router.post("/chat/cancel/{turn_id}")
    async def cancel_chat(turn_id: str):
        """Cancel the current synchronous chat waiter and prevent late UI delivery."""
        task = active_chat_tasks.get(str(turn_id))
        if not task or task.done():
            return {"ok": True, "cancelled": False, "turn_id": str(turn_id)}
        # Marks this as a user stop (not a client disconnect/shutdown) so the
        # chat handler answers cleanly instead of an ASGI 500 traceback.
        runtime_registry.mark_request_cancelled(f"turn:{turn_id}")
        task.cancel()
        return {"ok": True, "cancelled": True, "turn_id": str(turn_id)}

    @router.get("/runtime/providers")
    def runtime_providers(probe: bool = True):
        """Return normalized provider status without exposing credentials."""
        return runtime_registry.providers.snapshot(probe=probe)

    @router.post("/runtime/context")
    def runtime_context(req: RuntimeContextRequest):
        """Create a platform-neutral request context for a client adapter."""
        return runtime_registry.create_context(
            session_id=req.session_id,
            client=req.client,
            platform=req.platform,
            mode=req.mode,
            locale=req.locale,
            metadata=req.metadata,
        ).to_dict()

    @router.post("/runtime/events")
    def publish_runtime_event(req: RuntimeEventRequest):
        """Publish one bounded runtime event for future SSE/IPC adapters."""
        return runtime_registry.publish_event(
            event_type=req.event_type,
            source=req.source,
            request_id=req.request_id,
            payload=req.payload,
        ).to_dict()

    @router.get("/runtime/events")
    def runtime_events(limit: int = 50, chat_id: str | None = None, turn_id: str | None = None):
        return {"events": runtime_registry.list_events(limit=limit, chat_id=chat_id, turn_id=turn_id)}

    return router
