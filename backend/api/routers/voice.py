"""Voice runtime/session API router."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel


class VoiceStartRequest(BaseModel):
    microphone_index: int = -1
    microphone_enabled: bool = True
    source: str = "widget"
    chat_id: str | None = None
    replace: bool = False


class VoiceMicrophoneRequest(BaseModel):
    enabled: bool = True


class VoiceModelRequest(BaseModel):
    model_id: str


class VoiceBehaviourRequest(BaseModel):
    # "any": any recognised speech interrupts Jarvis; "stopwords": only stop words.
    barge_in: str | None = None
    # "sentences": one TTS request per sentence; "off": one request per answer.
    tts_streaming: str | None = None
    # Voice 2.0: "auto" | "online" | "local" | a provider id.
    intelligence_mode: str | None = None
    # "on": Fish audio starts while it is generated; "off": whole file.
    fish_stream: str | None = None
    # "gigaam": GigaAM v3 final transcript; "off": Vosk only.
    stt_final: str | None = None
    # The user's own NVIDIA API key (stored locally, never returned).
    nvidia_api_key: str | None = None


def create_voice_router(
    *,
    chat_store,
    voice_sessions,
    voice_runtime,
    voice_models_status,
    select_voice_model,
    local_response_service,
    offline_knowledge_service,
):
    router = APIRouter()

    @router.post("/voice/start")
    def voice_start(req: VoiceStartRequest):
        source = str(req.source or "widget").lower()
        chat_id = str(req.chat_id or "")
        if source == "chat":
            if not chat_id or not chat_store.get_session(chat_id):
                raise HTTPException(status_code=404, detail="Chat session not found")
        active = voice_sessions.active
        if active and not req.replace:
            # A widget start without a chat joins the running widget session
            # instead of creating yet another "Голосовой разговор" chat.
            same_chat = active.get("chat_id") == chat_id or (
                source == "widget" and not chat_id
            )
            if active.get("source") == source and same_chat and voice_runtime.enabled:
                result = voice_runtime.status()
                result["voice_session"] = active
                return result
            # Reject before creating anything: a 409 used to leave an empty
            # "Голосовой разговор" chat behind (A24-011).
            raise HTTPException(status_code=409, detail="Another voice session is active")
        if source == "widget" and not chat_id:
            created = chat_store.create_session("Голосовой разговор")
            chat_id = str(created.get("id"))
        if active:
            voice_runtime.stop()
        try:
            session = voice_sessions.start(source=source, chat_id=chat_id, replace=False)
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        voice_runtime.set_device(req.microphone_index)
        try:
            result = voice_runtime.start()
            result = voice_runtime.set_microphone_enabled(req.microphone_enabled)
        except Exception:
            voice_sessions.stop(session_id=session["session_id"])
            raise
        result["voice_session"] = session
        return result

    @router.post("/voice/microphone")
    def voice_microphone(req: VoiceMicrophoneRequest):
        return voice_runtime.set_microphone_enabled(req.enabled)

    @router.post("/voice/stop")
    def voice_stop():
        result = voice_runtime.stop()
        result["voice_session"] = voice_sessions.status()
        return result

    @router.post("/voice/turn/cancel")
    def voice_turn_cancel():
        """Stop the current voice turn but keep the voice session open.

        Stops playback, cancels a running generation and pending speech, and
        records the turn as cancelled/interrupted.  ``/voice/stop`` still
        closes the whole session.
        """
        result = voice_runtime.cancel_current_turn("user_stop")
        result["voice_session"] = voice_sessions.status()
        return result

    @router.get("/voice/settings")
    def voice_behaviour_settings():
        return voice_runtime.voice_settings()

    @router.post("/voice/settings")
    def save_voice_behaviour_settings(req: VoiceBehaviourRequest):
        """Persist Voice Mode behaviour switches (runtime config, no DB)."""
        from config import update_runtime_config

        updates: dict[str, str] = {}
        if req.barge_in is not None:
            value = str(req.barge_in).strip().lower()
            if value not in {"any", "stopwords"}:
                raise HTTPException(status_code=400, detail="barge_in must be any or stopwords")
            updates["JARVIS_VOICE_BARGE_IN"] = value
        if req.tts_streaming is not None:
            value = str(req.tts_streaming).strip().lower()
            if value not in {"sentences", "off"}:
                raise HTTPException(status_code=400, detail="tts_streaming must be sentences or off")
            updates["JARVIS_VOICE_TTS_STREAMING"] = value
        if req.intelligence_mode is not None:
            value = str(req.intelligence_mode).strip().lower()
            from services.provider_adapters import SUPPORTED_PROVIDERS

            if value not in {"auto", "online", "local", "legacy"} and value not in SUPPORTED_PROVIDERS:
                raise HTTPException(status_code=400, detail="unknown intelligence mode")
            updates["HEL_INTELLIGENCE_MODE"] = value
        if req.fish_stream is not None:
            value = str(req.fish_stream).strip().lower()
            if value not in {"on", "off"}:
                raise HTTPException(status_code=400, detail="fish_stream must be on or off")
            updates["JARVIS_FISH_STREAM"] = value
        if req.stt_final is not None:
            value = str(req.stt_final).strip().lower()
            if value not in {"gigaam", "off"}:
                raise HTTPException(status_code=400, detail="stt_final must be gigaam or off")
            updates["JARVIS_STT_FINAL"] = "" if value == "off" else value
        if req.nvidia_api_key is not None:
            key = str(req.nvidia_api_key).strip()
            if key and (len(key) > 200 or any(ch.isspace() for ch in key)):
                raise HTTPException(status_code=400, detail="invalid key")
            updates["HEL_NVIDIA_API_KEY"] = key
        if updates:
            update_runtime_config(updates)
        return voice_runtime.voice_settings()

    @router.post("/voice/session/start")
    def voice_session_start(req: VoiceStartRequest):
        req.source = "chat"
        return voice_start(req)

    @router.post("/voice/session/stop")
    def voice_session_stop():
        return voice_stop()

    @router.get("/voice/status")
    def voice_status():
        result = voice_runtime.status()
        result["voice_model"] = voice_models_status()
        result["voice_session"] = voice_sessions.status()
        return result

    @router.get("/voice/models")
    def voice_models():
        return voice_models_status()

    @router.get("/voice/library")
    def voice_library_status():
        return local_response_service.summary()

    @router.get("/voice/knowledge")
    def voice_knowledge_status():
        """Report the separate offline-knowledge catalog without exposing answers."""
        return offline_knowledge_service.summary()

    @router.post("/voice/model")
    def voice_model(req: VoiceModelRequest):
        try:
            return select_voice_model(req.model_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return router
