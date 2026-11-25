"""Voice Mode 2.0 / Phase D: integration hardening.

No microphone, sound device, provider, Knowledge catalog file or user
database is used.
"""

from __future__ import annotations

import os
import unittest
from types import SimpleNamespace
from unittest import mock

from services.voice_runtime import VoiceRuntime
from test_voice_persistence_phase31 import ROOT


class _Search:
    def __init__(self, fail: bool):
        self.fail = fail

    def context_bundle(self, text, limit):
        if self.fail:
            raise RuntimeError("catalog unreadable")
        return {}

    def answer(self, text, history):
        if self.fail:
            raise RuntimeError("catalog unreadable")
        return None


class KnowledgeErrorTests(unittest.TestCase):
    def _runtime(self, fail: bool):
        runtime = VoiceRuntime(ROOT, knowledge_search_service=SimpleNamespace(_local_responses=None))
        runtime._knowledge_search_service = _Search(fail)
        runtime._enabled = False
        runtime._start_model_acknowledgement = lambda: None
        spoken = []
        runtime._deliver_answer = lambda text, **kw: (spoken.append(text), True)[1]
        return runtime, spoken

    def test_broken_catalog_falls_back_to_the_model(self):
        runtime, spoken = self._runtime(fail=True)

        class LLM:
            def __init__(self, *a, **k):
                pass

            async def chat_stream(self, messages):
                yield "Ответ без библиотеки."

        with mock.patch("services.llm_service.LocalLLMService", LLM):
            runtime._respond_conversationally("что известно о марсе")
        self.assertEqual(spoken, ["Ответ без библиотеки."])
        self.assertEqual(runtime._last_error, "")
        self.assertEqual(runtime._last_turn_metrics.get("knowledge_error"), "RuntimeError")
        self.assertEqual(runtime._voice_stats.get("knowledge_error"), 2)


class WhisperGuardTests(unittest.TestCase):
    def _run_with(self, env):
        runtime = VoiceRuntime.__new__(VoiceRuntime)
        runtime._stop = mock.MagicMock()
        runtime._last_error = ""
        calls = []
        runtime._run_vad_whisper = lambda recognizer, vad: calls.append("whisper")
        runtime._run_vad_vosk = lambda vad: calls.append("vosk-silero")
        runtime._fail_runtime = lambda stage, error: calls.append(f"fail:{error}")
        fake_stt = SimpleNamespace(FasterWhisperRecognizer=type("R", (), {"available": staticmethod(lambda: True)}))
        fake_vad = SimpleNamespace(SileroVAD=type("V", (), {"available": staticmethod(lambda: True)}))
        with mock.patch.dict("sys.modules", {"voice_engine.stt": fake_stt, "voice_engine.vad": fake_vad}), \
                mock.patch.dict(os.environ, env, clear=False), \
                mock.patch("config.STT_ENGINE", "faster-whisper"):
            runtime._run()
        return runtime, calls

    def test_whisper_with_silero_is_not_loaded_together_by_default(self):
        os.environ.pop("JARVIS_STT_ALLOW_WHISPER_WITH_SILERO", None)
        runtime, calls = self._run_with({})
        self.assertEqual(calls, ["vosk-silero"])
        self.assertIn("OpenMP", runtime._stt_fallback_reason)

    def test_whisper_can_be_allowed_explicitly(self):
        _runtime, calls = self._run_with({"JARVIS_STT_ALLOW_WHISPER_WITH_SILERO": "1"})
        self.assertEqual(calls, ["whisper"])



if __name__ == "__main__":
    unittest.main()
