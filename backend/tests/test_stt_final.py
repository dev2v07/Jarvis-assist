"""Voice 2.0 stage 8: GigaAM v3 final transcript, off by default, Vosk fallback."""

import os
import sys
import types
import unittest
from unittest.mock import patch

import numpy as np

from voice_engine.stt_final import FinalSTT


class FinalSTTTests(unittest.TestCase):
    def setUp(self):
        os.environ.pop("JARVIS_STT_FINAL", None)

    def test_off_by_default(self):
        self.assertEqual(FinalSTT().transcribe(b"\x00\x00" * 1600), "")

    def test_uses_gigaam_when_enabled(self):
        seen = {}

        class Model:
            def recognize(self, audio, sample_rate=16000):
                seen["len"], seen["rate"] = len(audio), sample_rate
                return "  Включи Свет  "

        fake = types.SimpleNamespace(load_model=lambda model_id: Model())
        os.environ["JARVIS_STT_FINAL"] = "gigaam"
        try:
            with patch.dict(sys.modules, {"onnx_asr": fake}), \
                    patch.object(FinalSTT, "available", staticmethod(lambda: True)):
                text = FinalSTT().transcribe(np.zeros(1600, dtype="<i2").tobytes())
        finally:
            os.environ.pop("JARVIS_STT_FINAL", None)
        self.assertEqual(text, "включи свет")
        self.assertEqual(seen, {"len": 1600, "rate": 16000})

    def test_failure_returns_empty_for_vosk_fallback(self):
        fake = types.SimpleNamespace(load_model=lambda model_id: (_ for _ in ()).throw(OSError("no model")))
        os.environ["JARVIS_STT_FINAL"] = "gigaam"
        try:
            with patch.dict(sys.modules, {"onnx_asr": fake}), \
                    patch.object(FinalSTT, "available", staticmethod(lambda: True)):
                engine = FinalSTT()
                self.assertEqual(engine.transcribe(b"\x01\x00" * 100), "")
        finally:
            os.environ.pop("JARVIS_STT_FINAL", None)
        self.assertEqual(engine.last_error, "OSError")


if __name__ == "__main__":
    unittest.main()
