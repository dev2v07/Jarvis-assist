"""Voice 2.0 stage 6: Fish audio is played while it is still generated."""

import os
import unittest
from unittest.mock import MagicMock, patch

import numpy as np

from voice_engine import tts
from voice_engine.playback import MONITOR


def pcm(seconds, rate=44100, value=1000):
    return (np.full(int(seconds * rate), value, dtype="<i2")).tobytes()


class FishStreamingTests(unittest.TestCase):
    def setUp(self):
        tts._FISH_STATE["down_until"] = 0.0
        os.environ.pop("JARVIS_FISH_STREAM", None)

    def test_chunks_are_played_as_they_arrive(self):
        written = []
        fake_stream = MagicMock()
        fake_stream.write.side_effect = lambda data: written.append(len(data))
        chunks = [pcm(0.2)[:-1], pcm(0.2)[-1:] + pcm(0.3)]  # odd split must not drop a byte
        started = []
        with patch.object(tts._voice_models, "stream_fish_pcm", return_value=iter(chunks)), \
                patch.object(tts.sd, "RawOutputStream", return_value=fake_stream):
            self.assertTrue(tts.play_fish_stream("Привет", on_audio_start=lambda: started.append(1)))
        self.assertEqual(started, [1])
        self.assertEqual(sum(written), len(pcm(0.5)))
        self.assertAlmostEqual(tts.LAST_PLAYBACK["duration"], 0.5, places=2)
        self.assertFalse(MONITOR.active)
        fake_stream.stop.assert_called_once()
        self.assertEqual(tts.LAST_ENGINE["engine"], "fish_stream")

    def test_failure_before_first_chunk_raises_for_fallback(self):
        def broken(*args, **kwargs):
            raise RuntimeError("offline")
            yield b""  # noqa: unreachable - makes this a generator

        with patch.object(tts._voice_models, "stream_fish_pcm", side_effect=broken), \
                patch.object(tts.sd, "RawOutputStream") as output:
            with self.assertRaises(RuntimeError):
                tts.play_fish_stream("Привет")
        output.assert_not_called()

    def test_stop_aborts_playback(self):
        fake_stream = MagicMock()

        def chunks():
            yield pcm(0.1)
            tts.stop_stream()
            yield pcm(0.1)
            yield pcm(0.1)

        with patch.object(tts._voice_models, "stream_fish_pcm", return_value=chunks()), \
                patch.object(tts.sd, "RawOutputStream", return_value=fake_stream):
            tts.play_fish_stream("Привет")
        fake_stream.abort.assert_called_once()
        self.assertLess(fake_stream.write.call_count, 3)

    def test_streaming_only_for_fish_jarvis_and_switchable(self):
        self.assertTrue(tts.streaming_enabled("fish_jarvis"))
        self.assertFalse(tts.streaming_enabled("jarvis"))
        os.environ["JARVIS_FISH_STREAM"] = "off"
        self.assertFalse(tts.streaming_enabled("fish_jarvis"))
        os.environ.pop("JARVIS_FISH_STREAM")
        tts._FISH_STATE["down_until"] = 1e18
        self.assertFalse(tts.streaming_enabled("fish_jarvis"))

    def test_runtime_falls_back_when_stream_fails(self):
        from services.voice_runtime import VoiceRuntime

        runtime = VoiceRuntime.__new__(VoiceRuntime)
        import threading

        runtime._speaking = threading.Event()
        runtime._enabled = False
        runtime._phase = ""
        module = MagicMock()
        module.streaming_enabled.return_value = True
        module.play_fish_stream.side_effect = RuntimeError("offline")
        module._FISH_STATE = {"down_until": 0.0}
        module._fish_pause_seconds.return_value = 60.0
        self.assertFalse(runtime._play_fish_stream(module, "Привет", None, None))
        self.assertGreater(module._FISH_STATE["down_until"], 0.0)  # whole-file Fish is not retried at once


if __name__ == "__main__":
    unittest.main()
