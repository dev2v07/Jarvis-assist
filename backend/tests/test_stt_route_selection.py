from __future__ import annotations

import unittest
from pathlib import Path

from services.voice_runtime import VoiceRuntime


class STTRouteSelectionTests(unittest.TestCase):
    def test_vosk_route_preserves_pre_roll_before_vad_segment(self) -> None:
        # Voice Mode 2.0 (Phase C) moved segmentation out of voice_runtime.py
        # into voice_engine.turn_detector.  The guarantee is the same and is
        # now checked as behaviour instead of source text: the audio captured
        # just before the first voiced block stays in the utterance (at least
        # the former 6 blocks, ~192 ms).
        from voice_engine.turn_detector import BLOCK_MS, EndOfTurnConfig, UtteranceSegmenter

        source = (
            Path(__file__).resolve().parents[1] / "services" / "voice_runtime.py"
        ).read_text(encoding="utf-8")
        self.assertIn("UtteranceSegmenter(", source)
        self.assertGreaterEqual(EndOfTurnConfig().pre_roll_ms, 6 * BLOCK_MS)
        segmenter = UtteranceSegmenter()
        quiet = [bytes([index]) * 1024 for index in range(1, 9)]
        for index, block in enumerate(quiet):
            self.assertIsNone(segmenter.feed(block, False, index * 0.032))
        voiced = [b"\x7f" * 1024, b"\x7e" * 1024]
        self.assertIsNone(segmenter.feed(voiced[0], True, 0.3))
        self.assertEqual(segmenter.feed(voiced[1], True, 0.33), ("started", None))
        buffered = segmenter.buffered()
        self.assertEqual(buffered[-2:], voiced)
        self.assertEqual(buffered[:-2], quiet[-(len(buffered) - 2):])
        self.assertGreaterEqual(len(buffered) - 2, 6)

    def test_default_live_route_is_stable_vosk(self) -> None:
        self.assertEqual(VoiceRuntime._stt_engine_name(), "vosk-silero")

    def test_status_exposes_selected_stt_engine(self) -> None:
        runtime = VoiceRuntime.__new__(VoiceRuntime)
        runtime._enabled = False
        runtime._thread = None
        runtime._microphone_enabled = True
        runtime._device_index = -1
        runtime._last_transcript = ""
        runtime._last_response = ""
        runtime._last_error = ""
        runtime._tts_available = False
        runtime._phase = "выключен"
        runtime._conversation_thread = None
        runtime._conversation_queue = __import__("queue").Queue(maxsize=1)
        runtime._local_response_service = type("Library", (), {"summary": lambda self: {}})()
        self.assertEqual(runtime.status()["stt_engine"], "vosk-silero")


if __name__ == "__main__":
    unittest.main()
