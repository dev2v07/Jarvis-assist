"""Chat session CRUD router."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel


class ChatSessionRequest(BaseModel):
    title: str | None = None
    archived: bool | None = None
    mode: str | None = None


def create_chat_sessions_router(*, chat_store, normalize_session_mode):
    router = APIRouter()

    @router.get("/chat/sessions")
    def chat_sessions(include_archived: bool = False):
        return {"sessions": chat_store.list_sessions(include_archived=include_archived)}

    @router.post("/chat/sessions")
    def create_chat_session(payload: ChatSessionRequest):
        if "mode" in payload.model_fields_set and payload.mode:
            try:
                normalize_session_mode(payload.mode)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        session = chat_store.create_session(payload.title)
        if "mode" in payload.model_fields_set and payload.mode:
            session = chat_store.set_session_mode(session["id"], payload.mode) or session
        return session

    @router.patch("/chat/sessions/{chat_id}")
    def rename_chat_session(chat_id: str, payload: ChatSessionRequest):
        """Update title and/or chat mode without resetting the other field."""
        session = chat_store.get_session(chat_id)
        if not session:
            raise HTTPException(status_code=404, detail="Chat session not found")
        if "title" in payload.model_fields_set:
            session = chat_store.rename_session(chat_id, payload.title or "Новый чат") or session
        if "mode" in payload.model_fields_set:
            try:
                session = chat_store.set_session_mode(chat_id, payload.mode) or session
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        return session

    @router.post("/chat/sessions/{chat_id}/pin")
    def toggle_chat_session_pin(chat_id: str):
        try:
            session = chat_store.toggle_session_pin(chat_id)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        if not session:
            raise HTTPException(status_code=404, detail="Chat session not found")
        return session

    @router.post("/chat/sessions/{chat_id}/archive")
    def toggle_chat_session_archive(chat_id: str):
        session = chat_store.archive_session(chat_id)
        if not session:
            raise HTTPException(status_code=400, detail="Default or missing chat cannot be archived")
        return session

    @router.delete("/chat/sessions/{chat_id}")
    def delete_chat_session(chat_id: str):
        if not chat_store.delete_session(chat_id):
            raise HTTPException(status_code=400, detail="Default or missing chat cannot be deleted")
        return {"ok": True, "chat_id": chat_id}

    @router.delete("/chat/sessions/{chat_id}/messages")
    def clear_chat_history(chat_id: str):
        if not chat_store.clear_history(chat_id):
            raise HTTPException(status_code=404, detail="Chat session not found")
        return {"ok": True, "chat_id": chat_id, "cleared": True}

    return router
