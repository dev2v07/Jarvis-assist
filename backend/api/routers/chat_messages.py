"""Chat history, message and media-cache API router."""

from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel


class ReactionRequest(BaseModel):
    reaction: str
    actor: str = "user"


def create_chat_messages_router(*, chat_store):
    router = APIRouter()

    @router.get("/chat/history")
    def chat_history(chat_id: str = "default", limit: int = 100, latest: bool = False):
        return {"messages": chat_store.list_messages(chat_id, limit, latest=latest)}

    @router.get("/api/messages")
    def api_messages(
        chat_id: str = "default",
        limit: int = 100,
        after_id: str | None = None,
        before_id: str | None = None,
        ids: str = "",
    ):
        requested_ids = [value for value in ids.split(",") if value] if ids else None
        return {
            "data": chat_store.list_messages(
                chat_id,
                limit,
                after_id=after_id,
                before_id=before_id,
                ids=requested_ids,
            )
        }

    @router.delete("/api/messages/{message_id}")
    def api_delete_message(message_id: str):
        if not chat_store.delete_message(message_id):
            raise HTTPException(status_code=404, detail="Message not found")
        return {"ok": True, "message_id": message_id}

    @router.get("/api/media/{attachment_id}")
    def media_cache(attachment_id: str):
        """Serve only files registered by Jarvis' chat attachment cache."""
        record = chat_store.attachment_path(attachment_id)
        if not record:
            raise HTTPException(status_code=404, detail="Attachment not found")
        path, name, media_type = record
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Attachment is no longer available")
        return FileResponse(
            path,
            media_type=media_type,
            headers={"Content-Disposition": f"inline; filename*=UTF-8''{quote(name)}"},
        )

    @router.post("/chat/messages/{message_id}/reaction")
    def toggle_message_reaction(message_id: str, req: ReactionRequest):
        return chat_store.toggle_reaction(message_id, req.reaction, req.actor)

    @router.post("/chat/messages/{message_id}/pin")
    def toggle_message_pin(message_id: str, actor: str = "user"):
        return chat_store.toggle_pin(message_id, actor)

    return router
