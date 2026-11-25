"""Barge-in: stop words interrupt playback; Jarvis's own words do not."""

from __future__ import annotations

import queue
import threading
import unittest
from unittest import mock

from services.voice_runtime import VoiceRuntime
from voice_engine.tts_queue import TTSQueue


class BargeInTest(unittest.TestCase):
    def runtime(self):
        runtime = VoiceRuntime.__new__(VoiceRuntime)
        runtime._speaking = threading.Event()
        runtime._stop = threading.Event()
        runtime._tts_queue = None
        runtime._enabled = True
        runtime._phase = "говорю"
        runtime._follow_up_until = 0.0
        return runtime

    def test_interrupt_stops_audio_and_clears_pending_speech(self):
        runtime = self.runtime()
        spoken = []
        blocker = threading.Event()
        started = threading.Event()
        runtime._tts_queue = TTSQueue(lambda text: (spoken.append(text), started.set(), blocker.wait(2)))
        runtime._tts_queue.put("первая часть")
        self.assertTrue(started.wait(2))
        runtime._tts_queue.put("вторая часть")
        with mock.patch("sounddevice.stop") as stop:
            runtime._interrupt_speech("стой")
        stop.assert_called_once()
        blocker.set()
        runtime._tts_queue.wait_idle(2)
        self.assertEqual(spoken, ["первая часть"])
        self.assertEqual(runtime._phase, "слушаю")
        runtime._tts_queue.close()

    def test_audio_while_speaking_goes_to_barge_in_only(self):
        runtime = self.runtime()
        runtime._barge_queue = queue.Queue(maxsize=4)
        runtime._feed_barge_in(b"abc")
        self.assertEqual(runtime._barge_queue.get_nowait(), b"abc")

    def test_echo_guard_ignores_words_jarvis_is_saying(self):
        spoken = "я jarvis, ваш ассистент"
        active = {w for w in VoiceRuntime.BARGE_IN_WORDS if w not in spoken.replace("jarvis", "джарвис")}
        self.assertNotIn("джарвис", active)
        self.assertIn("стой", active)


if __name__ == "__main__":
    unittest.main()
