"""Physical audio/video hardware settings router."""

from __future__ import annotations

import os

from fastapi import APIRouter
from pydantic import BaseModel

from config import update_runtime_config


class HardwareSettings(BaseModel):
    audio_input_device: int = -1
    video_input_device: int = 0


def create_hardware_router(*, voice_runtime):
    router = APIRouter()

    @router.post("/hardware/settings")
    def save_hardware_settings(settings: HardwareSettings):
        """Persist physical audio/video device selections for voice and vision modules."""
        updates = {
            "JARVIS_MICROPHONE_INDEX": str(settings.audio_input_device),
            "JARVIS_CAMERA_INDEX": str(settings.video_input_device),
        }
        update_runtime_config(updates)
        os.environ.update(updates)
        voice_runtime.set_device(settings.audio_input_device)
        return {"ok": True, **updates}

    return router
