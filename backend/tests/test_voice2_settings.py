"""Voice 2.0 stage 9: intelligence/voice switches in /voice/settings."""

import os
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient


class _Runtime:
    def __init__(self):
        from services.voice_runtime import VoiceRuntime

        self.inner = VoiceRuntime.__new__(VoiceRuntime)

    def voice_settings(self):
        with patch.object(type(self.inner), "_vram_warning", staticmethod(lambda: "")):
            self.inner._barge_in_mode = lambda: "any"
            self.inner._tts_streaming_mode = lambda: "off"
            return type(self.inner).voice_settings(self.inner)


class Voice2SettingsTests(unittest.TestCase):
    def setUp(self):
        from api.routers.voice import create_voice_router

        self.saved = {}
        app = FastAPI()
        runtime = _Runtime()
        router = create_voice_router(
            chat_store=None, voice_sessions=object(), voice_runtime=runtime,
            voice_models_status=lambda: {}, select_voice_model=lambda model_id: {},
            local_response_service=None, offline_knowledge_service=None,
        )
        app.include_router(router)
        self.client = TestClient(app)
        self.env = patch.dict(os.environ, {"HEL_INTELLIGENCE_MODE": "auto", "HEL_NVIDIA_API_KEY": "secret-value"})
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def test_settings_report_modes_without_secrets(self):
        data = self.client.get("/voice/settings").json()
        self.assertEqual(data["intelligence_mode"], "auto")
        self.assertTrue(data["nvidia_key_set"])
        self.assertNotIn("secret-value", str(data))

    def test_save_validates_and_persists(self):
        with patch("config.update_runtime_config", side_effect=lambda updates: self.saved.update(updates)):
            ok = self.client.post("/voice/settings", json={"intelligence_mode": "local", "fish_stream": "off",
                                                            "stt_final": "gigaam", "nvidia_api_key": "nvapi-test"})
            self.assertEqual(ok.status_code, 200)
            self.assertNotIn("nvapi-test", ok.text)
            bad = self.client.post("/voice/settings", json={"intelligence_mode": "everything"})
            self.assertEqual(bad.status_code, 400)
        self.assertEqual(self.saved["HEL_INTELLIGENCE_MODE"], "local")
        self.assertEqual(self.saved["JARVIS_FISH_STREAM"], "off")
        self.assertEqual(self.saved["JARVIS_STT_FINAL"], "gigaam")
        self.assertEqual(self.saved["HEL_NVIDIA_API_KEY"], "nvapi-test")


if __name__ == "__main__":
    unittest.main()
