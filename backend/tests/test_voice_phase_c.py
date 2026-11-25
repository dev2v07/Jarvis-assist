"""Voice Mode 2.0 / Phase C: sentence speech, end of turn, echo gate, live text.

Pure logic and a temporary ChatStore with a fake speaker; no microphone,
sound device, provider or user database is used.  These are NOT
live-hardware acceptance tests (see docs/audit/JARVIS_VOICE_MODE_2_PHASE_C_REPORT.md
for the device-loop measurements).
"""

from __future__ import annotations

import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from services.chat_store import ChatStore
from services.voice_runtime import VOICE_INTERRUPTED_SOURCE, VoiceRuntime
from services.voice_session_manager import TERMINAL_TURN_STATUSES, VoiceSessionManager
from test_voice_persistence_phase31 import ROOT, PersistenceProbe
from voice_engine.playback import BLOCK_SECONDS, PlaybackMonitor
from voice_engine.speech_pipeline import SentenceSpeaker, SentenceSplitter, split_sentences
from voice_engine.turn_detector import (
    BLOCK_MS,
    EchoGate,
    EchoGateConfig,
    EndOfTurnConfig,
    UtteranceSegmenter,
    phrase_looks_unfinished,
)


class SentenceSplitterTests(unittest.TestCase):
    def test_stream_is_cut_at_sentence_ends_only(self):
        splitter = SentenceSplitter()
        out = []
        for delta in ("Небо голубое, ", "потому что свет рассеивается. ", "Синий свет ", "рассеивается сильнее! ", "Вот так"):
            out += splitter.feed(delta)
        self.assertEqual(out, ["Небо голубое, потому что свет рассеивается.", "Синий свет рассеивается сильнее!"])
        self.assertEqual(splitter.flush(), ["Вот так"])

    def test_tiny_fragments_are_not_spoken_alone(self):
        # "Да." would be one Fish request for one word; it is merged.
        self.assertEqual(split_sentences("Да. Конечно, сэр, сейчас расскажу подробнее."),
                         ["Да. Конечно, сэр, сейчас расскажу подробнее."])

    def test_endless_clause_is_broken_at_a_comma(self):
        text = "слово, " * 60
        parts = split_sentences(text, max_chars=120)
        self.assertGreater(len(parts), 2)
        self.assertTrue(all(len(part) <= 125 for part in parts))


class _Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


class SentenceSpeakerTests(unittest.TestCase):
    def _speaker(self, cancel: threading.Event, play=None, synth=None):
        played = []

        def default_play(audio, rate):
            played.append(audio)

        speaker = SentenceSpeaker(
            synth or (lambda text: (text, 1, False)),
            play or default_play,
            is_cancelled=cancel.is_set,
        )
        return speaker, played

    def test_sentences_play_in_order_and_are_reported_exactly(self):
        cancel = threading.Event()
        speaker, played = self._speaker(cancel)
        for sentence in ("Первое.", "Второе.", "Третье."):
            speaker.feed(sentence)
        speaker.finish()
        report = speaker.run()
        self.assertEqual(played, ["Первое.", "Второе.", "Третье."])
        self.assertEqual(report.played_text, "Первое. Второе. Третье.")
        self.assertEqual(report.requests, 3)

    def test_interrupted_sentence_is_not_part_of_the_spoken_text(self):
        cancel = threading.Event()

        def play(audio, rate):
            if audio == "Второе.":
                cancel.set()   # the user interrupts while sentence 2 sounds

        speaker, _ = self._speaker(cancel, play=play)
        for sentence in ("Первое.", "Второе.", "Третье."):
            speaker.feed(sentence)
        speaker.finish()
        report = speaker.run()
        self.assertEqual(report.played_text, "Первое.")
        self.assertEqual([s.state for s in report.segments], ["played", "interrupted", "skipped"])

    def test_failed_synthesis_is_reported_and_the_rest_continues(self):
        cancel = threading.Event()

        def synth(text):
            if text == "Сломано.":
                raise RuntimeError("fish down")
            return text, 1

        speaker, played = self._speaker(cancel, synth=synth)
        for sentence in ("Первое.", "Сломано.", "Третье."):
            speaker.feed(sentence)
        speaker.finish()
        report = speaker.run()
        self.assertEqual(played, ["Первое.", "Третье."])
        self.assertTrue(report.failed)

    def test_next_sentence_is_synthesized_while_the_previous_plays(self):
        cancel = threading.Event()
        synth_started = []
        release = threading.Event()

        def synth(text):
            synth_started.append(text)
            return text, 1

        def play(audio, rate):
            if audio == "Первое.":
                # While sentence 1 sounds, sentence 2 must already be prepared.
                deadline = time.monotonic() + 2
                while "Второе." not in synth_started and time.monotonic() < deadline:
                    time.sleep(0.005)
                release.set()

        speaker, _ = self._speaker(cancel, play=play, synth=synth)
        speaker.feed("Первое.")
        speaker.feed("Второе.")
        speaker.finish()
        speaker.run()
        self.assertTrue(release.is_set())


def _pcm(level: int, blocks: int = 1) -> bytes:
    return (level.to_bytes(2, "little", signed=True)) * 512 * blocks


class UtteranceSegmenterTests(unittest.TestCase):
    def _feed(self, segmenter, pattern, text=""):
        events, now = [], 0.0
        for voiced in pattern:
            now += BLOCK_MS / 1000.0
            event = segmenter.feed(_pcm(2000 if voiced else 0), voiced, now, text)
            if event:
                events.append(event)
        return events

    def test_short_pause_inside_a_phrase_does_not_end_it(self):
        segmenter = UtteranceSegmenter()
        pause = int(500 / BLOCK_MS)            # 0.5 s pause between words
        tail = int(EndOfTurnConfig().end_silence_ms / BLOCK_MS) + 1
        events = self._feed(segmenter, [True] * 15 + [False] * pause + [True] * 15 + [False] * tail)
        kinds = [kind for kind, _ in events]
        self.assertEqual(kinds, ["started", "utterance"])

    def test_unfinished_phrase_gets_more_time(self):
        segmenter = UtteranceSegmenter()
        gap = int(1000 / BLOCK_MS)             # 1 s: longer than a normal end of turn
        events = self._feed(segmenter, [True] * 15 + [False] * gap, text="я хотел спросить")
        self.assertEqual([kind for kind, _ in events], ["started"])
        self.assertTrue(segmenter.in_speech)
        self.assertTrue(phrase_looks_unfinished("мне нужно узнать"))
        self.assertFalse(phrase_looks_unfinished("который час"))

    def test_click_and_short_noise_are_not_speech(self):
        segmenter = UtteranceSegmenter()
        tail = int(EndOfTurnConfig().end_silence_ms / BLOCK_MS) + 1
        self.assertEqual(self._feed(segmenter, [True] + [False] * 30), [])          # one-block click
        events = self._feed(segmenter, [True] * 3 + [False] * tail)               # ~96 ms of "speech"
        self.assertEqual([kind for kind, _ in events], ["started", "discarded"])

    def test_pre_roll_keeps_the_beginning_of_the_phrase(self):
        segmenter = UtteranceSegmenter()
        for index in range(12):
            segmenter.feed(bytes([index + 1]) * 1024, False, index * 0.032)
        segmenter.feed(b"\x7f" * 1024, True, 0.5)
        segmenter.feed(b"\x7e" * 1024, True, 0.53)
        kept = len(segmenter.buffered()) - 2
        self.assertEqual(kept * BLOCK_MS, EndOfTurnConfig().pre_roll_ms // BLOCK_MS * BLOCK_MS)


class _FakeMonitor:
    def __init__(self):
        self.power = 0.0
        self.started = 0.0
        self.active = True

    def reference_power(self, now=None, max_lag=0.6):
        return self.power

    def started_at(self):
        return self.started

    def recently_played(self, now=None, tail=0.6):
        return self.active


class EchoGateTests(unittest.TestCase):
    def _gate(self, coupling: float):
        monitor = _FakeMonitor()
        monitor.power = 0.01                  # Jarvis plays at -20 dBFS
        gate = EchoGate(monitor)
        now = 1.0
        # Calibrate on echo only (after the settle time).
        for _ in range(40):
            now += BLOCK_SECONDS
            gate.update(0.01 * coupling, True, now)
        self.assertTrue(gate.calibrated)
        return gate, monitor, now

    def test_echo_alone_never_opens_the_gate(self):
        for coupling in (1e-4, 0.01, 0.25):
            gate, _monitor, now = self._gate(coupling)
            opened = False
            for _ in range(100):
                now += BLOCK_SECONDS
                opened = opened or gate.update(0.01 * coupling * 1.3, True, now)
            self.assertFalse(opened, f"echo opened the gate at coupling {coupling}")

    def test_person_louder_than_echo_opens_the_gate(self):
        gate, _monitor, now = self._gate(0.01)
        confirmed_after = None
        for index in range(20):
            now += BLOCK_SECONDS
            if gate.update(0.01 * 0.01 * 10.0, True, now):   # +10 dB over the echo
                confirmed_after = index + 1
                break
        self.assertIsNotNone(confirmed_after)
        self.assertLessEqual(confirmed_after, EchoGateConfig().hold_blocks)

    def test_gate_does_not_learn_during_the_echo_delay(self):
        monitor = _FakeMonitor()
        monitor.power = 0.01
        monitor.started = 1.0
        gate = EchoGate(monitor)
        # Silence right after playback start (echo not arrived) is ignored.
        for index in range(8):
            gate.update(1e-9, False, 1.0 + index * BLOCK_SECONDS)
        self.assertEqual(gate.calibrated_blocks, 0)

    def test_stop_word_needs_energy_that_echo_cannot_explain(self):
        gate, _monitor, now = self._gate(0.01)
        for _ in range(10):
            now += BLOCK_SECONDS
            gate.update(0.01 * 0.01, True, now)     # echo only
        self.assertFalse(gate.user_energy_recent(now))
        for _ in range(5):
            now += BLOCK_SECONDS
            gate.update(0.01 * 0.01 * 2.0, True, now)   # a voice over the echo
        self.assertTrue(gate.user_energy_recent(now))


class PlaybackMonitorTests(unittest.TestCase):
    def test_reference_follows_what_is_played(self):
        import numpy as np

        monitor = PlaybackMonitor()
        audio = np.concatenate([np.zeros(16000, dtype="float32"), 0.5 * np.ones(16000, dtype="float32")])
        monitor.begin(audio, 16000)
        start = monitor.started_at()
        self.assertEqual(monitor.reference_power(start + 0.5), 0.0)
        self.assertAlmostEqual(monitor.reference_power(start + 1.5), 0.25, places=3)
        monitor.end()
        self.assertFalse(monitor.active)
        self.assertTrue(monitor.recently_played(time.monotonic(), tail=1.0))


class EchoTranscriptTests(unittest.TestCase):
    def test_own_words_are_recognised_as_echo(self):
        said = "Небо голубое, потому что синий свет рассеивается в атмосфере сильнее."
        self.assertTrue(VoiceRuntime._looks_like_echo("синий свет рассеивается", said))
        self.assertFalse(VoiceRuntime._looks_like_echo("сколько будет дважды два", said))
        self.assertFalse(VoiceRuntime._looks_like_echo("", said))


class VoiceSettingsTests(unittest.TestCase):
    def test_defaults_and_switches(self):
        runtime = VoiceRuntime.__new__(VoiceRuntime)
        with mock.patch.dict("os.environ", {}, clear=False):
            import os

            os.environ.pop("JARVIS_VOICE_BARGE_IN", None)
            os.environ.pop("JARVIS_VOICE_TTS_STREAMING", None)
            self.assertEqual(runtime._barge_in_mode(), "any")
            self.assertEqual(runtime._tts_streaming_mode(), "off")
        with mock.patch.dict("os.environ", {"JARVIS_VOICE_BARGE_IN": "stopwords", "JARVIS_VOICE_TTS_STREAMING": "sentences"}):
            self.assertEqual(runtime._barge_in_mode(), "stopwords")
            self.assertEqual(runtime._tts_streaming_mode(), "sentences")
            self.assertEqual(runtime.voice_settings()["barge_in"], "stopwords")


class SdStopTests(unittest.TestCase):
    def test_stop_is_serialised_and_skipped_when_nothing_plays(self):
        from voice_engine.playback import MONITOR

        calls = []
        with mock.patch("sounddevice.stop", lambda: calls.append(1)):
            MONITOR.begin([0.0] * 16, 16000)
            VoiceRuntime._sd_stop()
            MONITOR.end()
            VoiceRuntime._sd_stop()      # nothing sounding any more: skipped
        self.assertEqual(calls, [1])


class LiveTextTests(unittest.TestCase):
    def test_upsert_and_live_status_do_not_change_the_schema(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            store = ChatStore(Path(tmp) / "state.db")
            store.create_session("chat", chat_id="c1")
            store.upsert_message_content(chat_id="c1", message_id="voice:t:assistant", role="assistant",
                                         content="Первое.", source="voice")
            store.set_live_status("voice:t:assistant", "speaking")
            row = store.get_message("voice:t:assistant")
            self.assertEqual((row["content"], row["status"]), ("Первое.", "speaking"))
            store.upsert_message_content(chat_id="c1", message_id="voice:t:assistant", role="assistant",
                                         content="Первое.", source=VOICE_INTERRUPTED_SOURCE)
            store.set_live_status("voice:t:assistant", "completed")
            rows = store.list_messages("c1")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["source"], VOICE_INTERRUPTED_SOURCE)
            self.assertEqual(rows[0]["status"], "completed")
            # Another chat's row is never overwritten through the same id.
            store.create_session("other", chat_id="c2")
            store.upsert_message_content(chat_id="c2", message_id="voice:t:assistant", role="assistant",
                                         content="чужое", source="voice")
            kept = store.get_message("voice:t:assistant")
            self.assertEqual((kept["chat_id"], kept["content"]), ("c1", "Первое."))
            self.assertEqual(store.list_messages("c2"), [])


class SentenceModeRuntimeTests(unittest.TestCase):
    """The runtime with sentence speech: exact heard part, live text, metrics."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.store = ChatStore(Path(self.tmp.name) / "state.db")
        self.store.create_session("C", chat_id="chat-1")
        self.sessions = VoiceSessionManager()
        self.runtime = PersistenceProbe(ROOT, self.store, self.sessions)
        self.session = self.sessions.start(source="chat", chat_id="chat-1")
        self.runtime._enabled = True
        self.runtime._start_model_acknowledgement = lambda: None
        self.runtime._response_router.route = lambda _c: SimpleNamespace(kind="conversation", intent=None)
        self.runtime._knowledge_search_service = SimpleNamespace(
            context_bundle=lambda text, limit: {},
            answer=lambda text, history: {"answer": "Первое предложение длинного ответа. Второе предложение длинного ответа. Третье предложение длинного ответа.", "id": "k1"},
        )
        self.played = []
        self.gate = threading.Event()
        self.runtime._synthesize_sentence = lambda text: (text, 1, False)

        def play(audio, rate, on_audio_start=None):
            self.played.append(audio)
            if len(self.played) == 2:
                self.gate.wait(3.0)   # hold sentence 2 so the test can interrupt it

        self.runtime._play_tts_audio = play
        self._env = mock.patch.dict("os.environ", {"JARVIS_VOICE_TTS_STREAMING": "sentences"})
        self._env.start()

    def tearDown(self):
        self.gate.set()
        self._env.stop()
        if self.runtime._tts_queue is not None:
            self.runtime._tts_queue.close()
        self.sessions.stop()
        self.tmp.cleanup()

    def _wait(self, predicate, timeout=3.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return True
            time.sleep(0.01)
        return False

    def test_interruption_keeps_exactly_the_sentences_played_to_the_end(self):
        self.runtime._handle_transcript("расскажи", turn_id="t1")
        text, turn_id, chat_id, session_id = self.runtime._conversation_queue.get_nowait()
        self.runtime._respond_conversationally(text, turn_id=turn_id, chat_id=chat_id, session_id=session_id)
        self.assertTrue(self._wait(lambda: len(self.played) == 2))
        live = self.store.get_message("voice:t1:assistant")
        # While sentence 2 sounds the chat already shows what is being said.
        self.assertEqual(live["status"], "speaking")
        self.assertIn("Первое предложение длинного ответа.", live["content"])
        self.runtime._interrupt_speech("стоп")
        self.gate.set()
        self.assertTrue(self._wait(lambda: (self.sessions.get_turn("t1") or {}).get("status") in TERMINAL_TURN_STATUSES))
        row = self.store.get_message("voice:t1:assistant")
        self.assertEqual(row["content"], "Первое предложение длинного ответа.")
        self.assertEqual(row["source"], VOICE_INTERRUPTED_SOURCE)
        self.assertEqual(row["status"], "completed")
        self.assertEqual(self.played, ["Первое предложение длинного ответа.", "Второе предложение длинного ответа."])
        marks = self.runtime._derive_metrics(self.runtime._turn_marks["t1"])
        self.assertEqual(marks["tts_mode"], "sentences")
        # Sentence 3 may already have been prepared while sentence 2 was
        # sounding (look-ahead synthesis); it is never played after the stop.
        self.assertLessEqual(marks["tts_requests"], 3)

    def test_uninterrupted_answer_is_saved_complete(self):
        self.gate.set()
        self.runtime._handle_transcript("расскажи", turn_id="t2")
        text, turn_id, chat_id, session_id = self.runtime._conversation_queue.get_nowait()
        self.runtime._respond_conversationally(text, turn_id=turn_id, chat_id=chat_id, session_id=session_id)
        self.assertTrue(self._wait(lambda: (self.sessions.get_turn("t2") or {}).get("status") == "completed"))
        row = self.store.get_message("voice:t2:assistant")
        self.assertEqual(row["source"], "voice")
        self.assertEqual(row["content"], "Первое предложение длинного ответа. Второе предложение длинного ответа. Третье предложение длинного ответа.")
        self.assertEqual(len(self.store.list_messages("chat-1")), 2)


class VoiceSettingsRouterTests(unittest.TestCase):
    def test_settings_are_validated_and_saved_to_runtime_config(self):
        from fastapi import HTTPException

        from api.routers.voice import VoiceBehaviourRequest, create_voice_router

        runtime = SimpleNamespace(voice_settings=lambda: {"barge_in": "x"})
        router = create_voice_router(
            chat_store=None, voice_sessions=VoiceSessionManager(), voice_runtime=runtime,
            voice_models_status=lambda: {}, select_voice_model=lambda _m: {},
            local_response_service=None, offline_knowledge_service=None,
        )
        save = next(r.endpoint for r in router.routes if r.path == "/voice/settings" and "POST" in r.methods)
        saved = []
        with mock.patch("config.update_runtime_config", saved.append):
            save(VoiceBehaviourRequest(barge_in="stopwords", tts_streaming="sentences"))
            with self.assertRaises(HTTPException):
                save(VoiceBehaviourRequest(barge_in="always"))
        self.assertEqual(saved, [{"JARVIS_VOICE_BARGE_IN": "stopwords", "JARVIS_VOICE_TTS_STREAMING": "sentences"}])

if __name__ == "__main__":
    unittest.main()
