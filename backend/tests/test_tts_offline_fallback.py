"""Voice 2.0 stage 1: Fish -> local XTTS (Jarvis Fish voice) fallback."""

import os
import unittest
from unittest.mock import patch

import numpy as np

from voice_engine import tts


class FishFallbackTests(unittest.TestCase):
    def setUp(self):
        tts._FISH_STATE["down_until"] = 0.0
        tts.LAST_ENGINE.update(engine="", reason="")
        self.env = patch.dict(os.environ, {}, clear=False)
        self.env.start()
        os.environ.pop("JARVIS_TTS_OFFLINE_FALLBACK", None)
        os.environ.pop("JARVIS_VOICE_SAMPLE", None)

    def tearDown(self):
        self.env.stop()
        tts._FISH_STATE["down_until"] = 0.0

    def test_fish_failure_speaks_with_local_jarvis_voice(self):
        local = (np.zeros(2400, dtype="float32"), 24000)
        with patch.object(tts._voice_models, "synthesize_fish", side_effect=RuntimeError("offline")) as fish, \
                patch.object(tts.XTTS_FISH, "synthesize", return_value=local) as xtts:
            audio, rate = tts.synthesize("Привет", model_id="fish_jarvis")
        self.assertEqual(rate, 24000)
        fish.assert_called_once()
        xtts.assert_called_once_with("Привет")
        self.assertEqual(tts.LAST_ENGINE["engine"], "xtts_fish")
        self.assertEqual(tts.LAST_ENGINE["reason"], "fish_failed")

    def test_fish_is_paused_after_failure_so_next_sentence_does_not_wait(self):
        local = (np.zeros(10, dtype="float32"), 24000)
        with patch.object(tts._voice_models, "synthesize_fish", side_effect=RuntimeError("offline")) as fish, \
                patch.object(tts.XTTS_FISH, "synthesize", return_value=local):
            tts.synthesize("Первое", model_id="fish_jarvis")
            tts.synthesize("Второе", model_id="fish_jarvis")
        self.assertEqual(fish.call_count, 1)
        self.assertEqual(tts.LAST_ENGINE["reason"], "fish_paused")

    def test_fallback_can_be_switched_off(self):
        os.environ["JARVIS_TTS_OFFLINE_FALLBACK"] = "off"
        with patch.object(tts._voice_models, "synthesize_fish", side_effect=RuntimeError("offline")), \
                patch.object(tts.XTTS_FISH, "synthesize") as xtts:
            with self.assertRaises(RuntimeError):
                tts.synthesize("Привет", model_id="fish_jarvis")
        xtts.assert_not_called()

    def test_other_fish_profile_never_falls_back_to_jarvis_voice(self):
        with patch.object(tts._voice_models, "synthesize_fish", side_effect=RuntimeError("offline")), \
                patch.object(tts.XTTS_FISH, "synthesize") as xtts:
            with self.assertRaises(RuntimeError):
                tts.synthesize("Привет", model_id="fish_dean")
        xtts.assert_not_called()

    def test_fish_success_uses_fish(self):
        import io

        import soundfile as sf

        buffer = io.BytesIO()
        sf.write(buffer, np.zeros(441, dtype="float32"), 44100, format="WAV")
        with patch.object(tts._voice_models, "synthesize_fish", return_value=buffer.getvalue()), \
                patch.object(tts.XTTS_FISH, "synthesize") as xtts:
            _audio, rate = tts.synthesize("Привет", model_id="fish_jarvis")
        self.assertEqual(rate, 44100)
        xtts.assert_not_called()
        self.assertEqual(tts.LAST_ENGINE["engine"], "fish")

    def test_local_jarvis_voice_uses_fish_reference_not_film_clip(self):
        local = (np.zeros(10, dtype="float32"), 24000)
        with patch.object(tts.XTTS_FISH, "synthesize", return_value=local) as xtts:
            tts.synthesize("Привет", model_id="jarvis")
        xtts.assert_called_once()
        self.assertEqual(tts.LAST_ENGINE["reason"], "selected")

    def test_status_reports_offline_voice(self):
        status = tts.voice_models_status()
        self.assertIn("offline_voice", status)
        self.assertTrue(status["offline_voice"]["fallback_enabled"])


class XttsEngineTests(unittest.TestCase):
    def test_reference_is_fish_recording(self):
        from voice_engine import xtts_engine

        refs = xtts_engine.reference_paths()
        if not refs:
            self.skipTest("no Fish reference audio in this checkout")
        for ref in refs:
            self.assertNotIn("voice_engine\\sound", ref.replace("/", "\\"))

    def test_nan_audio_is_rejected(self):
        from voice_engine import xtts_engine

        engine = xtts_engine.XttsFishVoice()

        class Model:
            def inference(self, *args, **kwargs):
                return {"wav": np.array([np.nan, 0.1], dtype="float32")}

        engine._model = Model()
        engine._latents = (object(), object())
        engine._threads = 4
        with self.assertRaises(RuntimeError):
            engine.synthesize("Привет")
        self.assertTrue(engine.last_error)
        self.assertEqual(engine._threads, 1)  # NaN with threads -> single thread from now on

    def test_threads_are_restored_after_synthesis(self):
        import torch

        from voice_engine import xtts_engine

        engine = xtts_engine.XttsFishVoice()

        class Model:
            def inference(self, *args, **kwargs):
                return {"wav": np.zeros(24, dtype="float32")}

        engine._model = Model()
        engine._latents = (object(), object())
        engine._threads = 3
        before = torch.get_num_threads()
        engine.synthesize("Привет")
        self.assertEqual(torch.get_num_threads(), before)


if __name__ == "__main__":
    unittest.main()
