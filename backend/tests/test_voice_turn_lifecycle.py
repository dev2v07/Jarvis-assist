"""Voice Mode 2.0 / Phase B: turn ownership, cancellation and interrupted answers.

Everything here runs on a temporary ChatStore with a fake LLM stream and a
fake speaker.  No microphone, sound device, provider or user database is
touched; these are NOT live-microphone acceptance tests.
"""

from __future__ import annotations

import asyncio
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from services.chat_store import ChatStore
from services.voice_runtime import (
    INTERRUPTED_CONTEXT_NOTE,
    INTERRUPTED_EMPTY_TEXT,
    STOPPED_EMPTY_TEXT,
    VOICE_INTERRUPTED_SOURCE,
    VoiceRuntime,
)
from services.voice_session_manager import TERMINAL_TURN_STATUSES, VoiceSessionManager
from test_voice_persistence_phase31 import ROOT, PersistenceProbe
from voice_engine.tts_queue import SpeechJob, TTSQueue


ANSWER = "Первое предложение ответа. Второе предложение ответа. Третье предложение ответа."


class _Speaker:
    """Stands in for the sound device: playback lasts until released/stopped."""

    def __init__(self):
        self.started = threading.Event()
        self.release = threading.Event()
        self.spoken: list[str] = []
        self.duration = 9.0
        self.instant = False

    def stop(self, *_args, **_kwargs):  # replaces sounddevice.stop
        self.release.set()


class TurnProbe(PersistenceProbe):
    """PersistenceProbe with the real answer delivery and a fake speaker."""

    def __init__(self, *args, speaker: _Speaker, **kwargs):
        super().__init__(*args, **kwargs)
        self.speaker = speaker

    def _start_model_acknowledgement(self):
        return None

    def _speak_tts(self, text: str) -> None:
        speaker = self.speaker
        speaker.spoken.append(text)
        self._last_playback_window = (time.monotonic(), speaker.duration)
        self._speaking.set()
        speaker.started.set()
        try:
            if not speaker.instant:
                speaker.release.wait(5.0)
        finally:
            self._speaking.clear()


class _FakeLLM:
    """LocalLLMService double; behaviour is set per test through class fields."""

    reply = ANSWER
    gate: threading.Event | None = None      # stream waits for it before the first token
    started: threading.Event | None = None
    calls = 0

    def __init__(self, *args, **kwargs):
        pass

    async def chat_stream(self, _messages):
        type(self).calls += 1
        if type(self).started is not None:
            type(self).started.set()
        gate = type(self).gate
        while gate is not None and not gate.is_set():
            await asyncio.sleep(0.01)
        for word in type(self).reply.split(" "):
            yield word + " "


class VoiceSessionManagerTurnTests(unittest.TestCase):
    def test_turn_has_identity_and_single_current_owner(self):
        sessions = VoiceSessionManager()
        session = sessions.start(source="chat", chat_id="chat-1")
        self.assertIn("started_at", session)
        turn, previous = sessions.begin_turn(turn_id="t1")
        self.assertIsNone(previous)
        self.assertEqual(turn["session_id"], session["session_id"])
        self.assertEqual(turn["chat_id"], "chat-1")
        self.assertEqual(turn["status"], "processing")
        self.assertTrue(sessions.is_turn_current("t1"))
        _turn2, previous = sessions.begin_turn(turn_id="t2")
        self.assertEqual(previous["turn_id"], "t1")
        self.assertFalse(sessions.is_turn_current("t1"))
        self.assertEqual(sessions.status()["current_turn"]["turn_id"], "t2")
        self.assertEqual(sessions.status()["current_turn_id"], "t2")

    def test_repeated_begin_is_not_a_new_turn(self):
        sessions = VoiceSessionManager()
        sessions.begin_turn(turn_id="t1")
        sessions.set_turn_status("t1", "generating")
        turn, previous = sessions.begin_turn(turn_id="t1")
        self.assertIsNone(previous)
        self.assertEqual(turn["status"], "generating")

    def test_cancelled_or_finished_turn_refuses_late_updates(self):
        sessions = VoiceSessionManager()
        sessions.begin_turn(turn_id="t1")
        self.assertTrue(sessions.set_turn_status("t1", "generating", generation_id="g1"))
        sessions.cancel_turn("t1", "user_stop")
        self.assertTrue(sessions.is_cancelled("t1"))
        self.assertFalse(sessions.set_turn_status("t1", "speaking"))
        self.assertTrue(sessions.finish_turn("t1", "cancelled"))
        self.assertFalse(sessions.finish_turn("t1", "completed"))
        turn = sessions.get_turn("t1")
        self.assertEqual(turn["status"], "cancelled")
        self.assertEqual(turn["cancel_reason"], "user_stop")
        self.assertIsNotNone(turn["completed_at"])

    def test_closing_the_session_cancels_its_live_turn(self):
        sessions = VoiceSessionManager()
        session = sessions.start(source="chat", chat_id="chat-1")
        sessions.begin_turn(turn_id="t1")
        sessions.stop(session_id=session["session_id"])
        self.assertTrue(sessions.is_cancelled("t1"))
        self.assertEqual(sessions.get_turn("t1")["cancel_reason"], "session_closed")

    def test_unknown_statuses_are_rejected(self):
        sessions = VoiceSessionManager()
        sessions.begin_turn(turn_id="t1")
        with self.assertRaises(ValueError):
            sessions.set_turn_status("t1", "completed")
        with self.assertRaises(ValueError):
            sessions.finish_turn("t1", "speaking")


class TTSQueueJobTests(unittest.TestCase):
    def test_guard_refusal_is_never_spoken_and_settles_once(self):
        spoken, outcomes = [], []
        tts = TTSQueue(spoken.append)
        try:
            tts.put_job(SpeechJob("старый ответ", guard=lambda: False, on_done=lambda o, e: outcomes.append(o)))
            tts.put_job(SpeechJob("новый ответ", guard=lambda: True, on_done=lambda o, e: outcomes.append(o)))
            self.assertTrue(tts.wait_idle(2))
        finally:
            tts.close()
        self.assertEqual(spoken, ["новый ответ"])
        self.assertEqual(outcomes, ["skipped", "spoken"])

    def test_clear_settles_dropped_jobs_and_keeps_idle_waiters(self):
        blocker, started, outcomes = threading.Event(), threading.Event(), []
        tts = TTSQueue(lambda text: (started.set(), blocker.wait(2)))
        try:
            tts.put("играет")
            self.assertTrue(started.wait(2))
            tts.put_job(SpeechJob("в очереди", on_done=lambda o, e: outcomes.append(o)))
            waiter = threading.Thread(target=lambda: outcomes.append(tts.wait_idle(3)))
            waiter.start()
            time.sleep(0.05)
            tts.clear()
            self.assertEqual(outcomes, ["skipped"])
            blocker.set()
            waiter.join(3)
            self.assertEqual(outcomes, ["skipped", True])
        finally:
            tts.close()

    def test_failed_speech_reports_failed(self):
        outcomes = []

        def boom(_text):
            raise RuntimeError("tts down")

        tts = TTSQueue(boom, lambda error: outcomes.append(type(error).__name__))
        try:
            tts.put_job(SpeechJob("ответ", on_done=lambda o, e: outcomes.append(o)))
            self.assertTrue(tts.wait_idle(2))
        finally:
            tts.close()
        self.assertEqual(outcomes, ["RuntimeError", "failed"])


class SpokenPrefixTests(unittest.TestCase):
    def test_only_fully_played_sentences_are_kept(self):
        prefix = VoiceRuntime._spoken_prefix
        self.assertEqual(prefix(ANSWER, 0.0), "")
        self.assertEqual(prefix(ANSWER, 0.2), "")
        self.assertEqual(prefix(ANSWER, 0.5), "Первое предложение ответа.")
        self.assertEqual(
            prefix(ANSWER, 0.9), "Первое предложение ответа. Второе предложение ответа."
        )
        self.assertEqual(prefix(ANSWER, 1.0), ANSWER)

    def test_estimate_never_includes_the_sentence_being_spoken(self):
        # Exactly at a proportional sentence boundary the margin still keeps
        # the just-finished sentence out: the estimate must err on silence.
        two = "Раз два три. Четыре пять шесть."   # boundary at 12/30 = 0.4
        self.assertEqual(VoiceRuntime._spoken_prefix(two, 0.4), "")
        self.assertEqual(VoiceRuntime._spoken_prefix(two, 0.7), "Раз два три.")


class VoiceTurnRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.store = ChatStore(Path(self.tmp.name) / "state.db")
        self.store.create_session("Phase B", chat_id="chat-1")
        self.sessions = VoiceSessionManager()
        self.speaker = _Speaker()
        self.runtime = TurnProbe(ROOT, self.store, self.sessions, speaker=self.speaker)
        self.session = self.sessions.start(source="chat", chat_id="chat-1")
        self.runtime._enabled = True
        self.runtime._response_router.route = lambda _c: SimpleNamespace(kind="conversation", intent=None)
        self.runtime._knowledge_search_service = SimpleNamespace(
            context_bundle=lambda text, limit: {}, answer=lambda text, history: None,
        )
        _FakeLLM.reply = ANSWER
        _FakeLLM.gate = None
        _FakeLLM.started = None
        _FakeLLM.calls = 0
        self._patches = [
            mock.patch("services.llm_service.LocalLLMService", _FakeLLM),
            mock.patch("sounddevice.stop", self.speaker.stop),
        ]
        for patch in self._patches:
            patch.start()

    def tearDown(self):
        self.speaker.release.set()
        if self.runtime._tts_queue is not None:
            self.runtime._tts_queue.close()
        for patch in self._patches:
            patch.stop()
        self.sessions.stop()
        self.tmp.cleanup()

    # -- helpers -----------------------------------------------------
    def _rows(self):
        return [(r["role"], r["content"], r["source"]) for r in self.store.list_messages("chat-1")]

    def _ask(self, text: str, turn_id: str):
        """Accept a user utterance like the turn worker does, then answer it."""
        self.runtime._handle_transcript(text, turn_id=turn_id)
        item = self.runtime._conversation_queue.get_nowait()
        self.runtime._conversation_queue.task_done()
        return item

    def _answer(self, item):
        text, turn_id, chat_id, session_id = item
        self.runtime._respond_conversationally(
            text, turn_id=turn_id, chat_id=chat_id, session_id=session_id
        )

    def _wait(self, predicate, timeout=3.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return True
            time.sleep(0.01)
        return False

    def _turn(self, turn_id):
        return self.sessions.get_turn(turn_id)

    # -- completed answer ---------------------------------------------
    def test_answer_is_recorded_only_after_it_was_spoken(self):
        item = self._ask("расскажи что-нибудь", "t-ok")
        self._answer(item)
        self.assertTrue(self.speaker.started.wait(2))
        # Still playing: the chat must not show the answer as delivered.
        self.assertEqual([r[0] for r in self._rows()], ["user"])
        self.assertEqual(self._turn("t-ok")["status"], "speaking")
        self.speaker.release.set()
        self.assertTrue(self._wait(lambda: len(self._rows()) == 2))
        self.assertEqual(self._rows()[1], ("assistant", ANSWER, "voice"))
        turn = self._turn("t-ok")
        self.assertEqual(turn["status"], "completed")
        self.assertEqual(turn["user_message_id"], "voice:t-ok:user")
        self.assertEqual(turn["assistant_message_id"], "voice:t-ok:assistant")
        self.assertEqual(self.runtime._conversation_history[-1]["content"], ANSWER)

    # -- Stop during generation ---------------------------------------
    def test_stop_during_generation_cancels_and_no_late_answer(self):
        _FakeLLM.gate = threading.Event()
        _FakeLLM.started = threading.Event()
        item = self._ask("долгий вопрос", "t-stop")
        worker = threading.Thread(target=self._answer, args=(item,))
        worker.start()
        self.assertTrue(_FakeLLM.started.wait(2))
        self.assertEqual(self._turn("t-stop")["status"], "generating")
        began = time.perf_counter()
        self.runtime.cancel_current_turn("user_stop")
        worker.join(2.0)
        stop_seconds = time.perf_counter() - began
        self.assertFalse(worker.is_alive(), "generation did not stop")
        self.assertLess(stop_seconds, 1.0)
        # Even if the provider answers afterwards, nothing is spoken or saved.
        _FakeLLM.gate.set()
        time.sleep(0.2)
        self.assertEqual(self.speaker.spoken, [])
        rows = self._rows()
        self.assertEqual(rows[0][0], "user")
        self.assertEqual(rows[1], ("assistant", STOPPED_EMPTY_TEXT, VOICE_INTERRUPTED_SOURCE))
        self.assertEqual(len(rows), 2)
        turn = self._turn("t-stop")
        self.assertEqual(turn["status"], "cancelled")
        self.assertEqual(turn["cancel_reason"], "user_stop")
        self.assertIn("stop_ms", self.runtime._last_turn_metrics)

    def test_next_utterance_after_stop_is_answered(self):
        _FakeLLM.gate = threading.Event()
        _FakeLLM.started = threading.Event()
        item = self._ask("первый вопрос", "t-a")
        worker = threading.Thread(target=self._answer, args=(item,))
        worker.start()
        self.assertTrue(_FakeLLM.started.wait(2))
        self.runtime.cancel_current_turn("user_stop")
        worker.join(2.0)
        _FakeLLM.gate = None
        self.speaker.instant = True
        self._answer(self._ask("второй вопрос", "t-b"))
        self.assertTrue(self._wait(lambda: (self._turn("t-b") or {}).get("status") == "completed"))
        self.assertEqual(self.speaker.spoken, [ANSWER])
        self.assertEqual(self.store.get_message("voice:t-b:assistant")["content"], ANSWER)

    # -- late answer of a superseded turn ------------------------------
    def test_new_utterance_supersedes_generating_turn(self):
        _FakeLLM.gate = threading.Event()
        _FakeLLM.started = threading.Event()
        old = self._ask("старый вопрос", "t-old")
        worker = threading.Thread(target=self._answer, args=(old,))
        worker.start()
        self.assertTrue(_FakeLLM.started.wait(2))
        new = self._ask("новый вопрос", "t-new")  # user spoke again
        worker.join(2.0)
        self.assertFalse(worker.is_alive())
        self.assertEqual(self._turn("t-old")["status"], "cancelled")
        self.assertEqual(self._turn("t-old")["cancel_reason"], "superseded")
        _FakeLLM.gate = None
        self.speaker.instant = True
        self._answer(new)
        self.assertTrue(self._wait(lambda: (self._turn("t-new") or {}).get("status") == "completed"))
        self.assertIsNone(self.store.get_message("voice:t-old:assistant"))
        self.assertEqual(self.speaker.spoken, [ANSWER])
        self.assertEqual([r[0] for r in self._rows()], ["user", "user", "assistant"])

    def test_generated_but_unspoken_answer_of_stale_turn_is_dropped(self):
        """The provider finished, but the turn was cancelled before speech."""
        item = self._ask("вопрос", "t-late")
        original = self.runtime._run_generation

        def finish_then_cancel(coroutine):
            result = original(coroutine)
            self.sessions.cancel_turn("t-late", "user_stop")
            return result

        with mock.patch.object(self.runtime, "_run_generation", finish_then_cancel):
            self._answer(item)
        time.sleep(0.1)
        self.assertEqual(self.speaker.spoken, [])
        self.assertIsNone(self.store.get_message("voice:t-late:assistant"))
        self.assertEqual(self.runtime._last_turn_metrics.get("route"), "cancelled")

    # -- interruption while speaking -----------------------------------
    def _speak_then(self, turn_id: str, seconds_played: float, action):
        item = self._ask("вопрос", turn_id)
        self._answer(item)
        self.assertTrue(self.speaker.started.wait(2))
        started_at, duration = self.runtime._last_playback_window
        # Pretend the playback started ``seconds_played`` ago.
        self.runtime._last_playback_window = (time.monotonic() - seconds_played, duration)
        action()
        self.assertTrue(self._wait(lambda: (self._turn(turn_id) or {}).get("status") in TERMINAL_TURN_STATUSES))

    def test_barge_in_keeps_only_fully_played_sentences(self):
        self._speak_then("t-barge", 4.5, lambda: self.runtime._interrupt_speech("стой"))
        rows = self._rows()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1], ("assistant", "Первое предложение ответа.", VOICE_INTERRUPTED_SOURCE))
        turn = self._turn("t-barge")
        self.assertEqual(turn["status"], "interrupted")
        self.assertEqual(turn["cancel_reason"], "barge_in")
        # The model context knows the rest was not heard.
        last = self.runtime._conversation_history[-1]["content"]
        self.assertEqual(last, "Первое предложение ответа." + INTERRUPTED_CONTEXT_NOTE)
        self.assertNotIn("Третье", last)

    def test_interrupt_at_the_very_start_records_no_unheard_text(self):
        self._speak_then("t-early", 0.2, lambda: self.runtime.cancel_current_turn("user_stop"))
        row = self.store.get_message("voice:t-early:assistant")
        self.assertEqual(row["content"], INTERRUPTED_EMPTY_TEXT)
        self.assertEqual(row["source"], VOICE_INTERRUPTED_SOURCE)
        self.assertNotIn("предложение", row["content"])
        self.assertEqual(self._turn("t-early")["status"], "interrupted")

    def test_closing_the_session_mid_speech_keeps_the_interrupted_row_in_its_chat(self):
        self.store.create_session("Другой чат", chat_id="chat-2")

        def close_and_switch():
            self.runtime._thread = None
            self.runtime.stop()
            self.sessions.start(source="chat", chat_id="chat-2")

        self._speak_then("t-close", 8.0, close_and_switch)
        row = self.store.get_message("voice:t-close:assistant")
        self.assertIsNotNone(row)
        self.assertEqual(row["chat_id"], "chat-1")
        self.assertEqual(row["source"], VOICE_INTERRUPTED_SOURCE)
        self.assertEqual(row["content"], "Первое предложение ответа. Второе предложение ответа.")
        self.assertEqual(self.store.list_messages("chat-2"), [])
        self.assertEqual(self._turn("t-close")["cancel_reason"], "session_closed")

    def test_new_request_while_old_answer_plays_stops_the_old_audio(self):
        self._speak_then(
            "t-playing", 4.5,
            lambda: self.runtime._handle_transcript("другой вопрос", turn_id="t-next"),
        )
        self.assertTrue(self.speaker.release.is_set(), "old playback was not stopped")
        row = self.store.get_message("voice:t-playing:assistant")
        self.assertEqual(row["source"], VOICE_INTERRUPTED_SOURCE)
        self.assertEqual(row["content"], "Первое предложение ответа.")
        self.assertEqual(self._turn("t-playing")["cancel_reason"], "superseded")
        self.assertTrue(self.sessions.is_turn_current("t-next"))

    def test_repeated_outcome_callbacks_do_not_duplicate_the_answer(self):
        self.speaker.instant = True
        self._answer(self._ask("вопрос", "t-dup"))
        self.assertTrue(self._wait(lambda: (self._turn("t-dup") or {}).get("status") == "completed"))
        self.runtime._settle_answer("t-dup", "spoken")
        self.runtime._settle_answer("t-dup", "skipped")
        self.runtime._cancel_turn("t-dup", "user_stop")
        rows = self._rows()
        self.assertEqual([r[0] for r in rows], ["user", "assistant"])
        self.assertEqual(rows[1][2], "voice")
        self.assertEqual(self._turn("t-dup")["status"], "completed")

    def test_tts_failure_keeps_the_text_answer_and_marks_turn_failed(self):
        def broken(_text):
            raise RuntimeError("fish down")

        self.runtime._speak_tts = broken
        self._answer(self._ask("вопрос", "t-tts"))
        self.assertTrue(self._wait(lambda: (self._turn("t-tts") or {}).get("status") == "failed"))
        row = self.store.get_message("voice:t-tts:assistant")
        self.assertEqual((row["content"], row["source"]), (ANSWER, "voice"))

    # -- history / context ---------------------------------------------
    def test_interrupted_rows_stay_in_history_and_context(self):
        self.store.add_message(chat_id="chat-1", role="user", content="вопрос", source="voice")
        self.store.add_message(
            chat_id="chat-1", role="assistant", content="Начало ответа.",
            source=VOICE_INTERRUPTED_SOURCE, message_id="voice:x:assistant",
        )
        self.store.add_message(
            chat_id="chat-1", role="assistant", content=STOPPED_EMPTY_TEXT,
            source=VOICE_INTERRUPTED_SOURCE, message_id="voice:y:assistant",
        )
        self.assertEqual(
            [m["source"] for m in self.store.list_messages("chat-1")],
            ["voice", VOICE_INTERRUPTED_SOURCE, VOICE_INTERRUPTED_SOURCE],
        )
        self.runtime._load_conversation_context("chat-1", force=True)
        self.assertEqual(
            [m["content"] for m in self.runtime._conversation_history],
            ["вопрос", "Начало ответа." + INTERRUPTED_CONTEXT_NOTE, STOPPED_EMPTY_TEXT],
        )

    def test_ordinary_voice_messages_keep_their_source(self):
        self.runtime.early_handler_result = True
        self.runtime._handle_transcript("открой браузер", turn_id="t-cmd")
        self.assertEqual([r[2] for r in self._rows()], ["voice", "voice"])
        self.assertEqual(self._turn("t-cmd")["status"], "completed")

    # -- commands off the microphone thread -----------------------------
    def test_submit_does_not_block_the_caller_and_keeps_order(self):
        handled, gate = [], threading.Event()

        def slow_dispatch(text):
            gate.wait(2.0)
            handled.append(text)

        self.runtime._dispatch_transcript = slow_dispatch
        self.runtime._stop.clear()
        self.runtime._ensure_turn_worker()
        try:
            began = time.perf_counter()
            for text in ("первая", "вторая", "третья"):
                self.runtime._submit_transcript(text)
            self.assertLess(time.perf_counter() - began, 0.2)
            self.assertEqual(handled, [])
            gate.set()
            self.assertTrue(self._wait(lambda: len(handled) == 3))
            self.assertEqual(handled, ["первая", "вторая", "третья"])
            self.assertEqual(threading.current_thread().name != "jarvis-voice-turns", True)
        finally:
            self.runtime._stop.set()
            self.runtime._turn_thread.join(2.0)
            self.runtime._stop.clear()

    def test_submit_without_worker_is_synchronous_as_before(self):
        handled = []
        self.runtime._dispatch_transcript = handled.append
        self.runtime._submit_transcript("реплика")
        self.assertEqual(handled, ["реплика"])

    def test_command_still_uses_the_same_handler_chain(self):
        """Routing is unchanged: the turn worker calls the same entry point."""
        self.runtime.early_handler_result = True
        self.runtime._stop.clear()
        self.runtime._ensure_turn_worker()
        try:
            self.runtime._submit_transcript("открой браузер")
            self.assertTrue(self._wait(lambda: self.runtime.feedback == ["Команда выполнена."]))
            self.assertTrue(self._wait(lambda: len(self._rows()) == 2))
        finally:
            self.runtime._stop.set()
            self.runtime._turn_thread.join(2.0)
            self.runtime._stop.clear()

    # -- long dialogue ---------------------------------------------------
    def test_thirty_sequential_turns_leave_no_stale_state(self):
        self.speaker.instant = True
        threads_before = threading.active_count()
        for index in range(30):
            turn_id = f"t-long-{index:02d}"
            _FakeLLM.reply = f"Ответ номер {index}."
            self._answer(self._ask(f"вопрос номер {index}", turn_id))
            self.assertTrue(
                self._wait(lambda: (self._turn(turn_id) or {}).get("status") == "completed"),
                f"turn {index} did not complete",
            )
        rows = self._rows()
        self.assertEqual(len(rows), 60)
        self.assertEqual([r[0] for r in rows], ["user", "assistant"] * 30)
        self.assertEqual(rows[-1][1], "Ответ номер 29.")
        self.assertEqual(len(self.speaker.spoken), 30)            # nothing replayed
        self.assertEqual(len(set(self.speaker.spoken)), 30)
        self.assertEqual(self.sessions.live_turns(), [])           # no leaked turn
        self.assertEqual(self.runtime._pending_answers, {})
        self.assertLessEqual(len(self.runtime._conversation_history), 16)
        self.assertEqual(self.runtime._conversation_history[-1]["content"], "Ответ номер 29.")
        self.assertLessEqual(threading.active_count(), threads_before + 1)  # only the TTS worker
        self.assertLessEqual(len(self.sessions.recent_turns()), VoiceSessionManager.RECENT_TURNS)


class VoiceTurnCancelRouterTest(unittest.TestCase):
    def test_turn_cancel_keeps_the_session_open(self):
        from api.routers.voice import create_voice_router

        sessions = VoiceSessionManager()
        session = sessions.start(source="chat", chat_id="chat-1")
        calls = []
        runtime = SimpleNamespace(
            cancel_current_turn=lambda reason: (calls.append(reason), {"enabled": True})[1],
        )
        router = create_voice_router(
            chat_store=None, voice_sessions=sessions, voice_runtime=runtime,
            voice_models_status=lambda: {}, select_voice_model=lambda _m: {},
            local_response_service=None, offline_knowledge_service=None,
        )
        cancel = next(r.endpoint for r in router.routes if r.path == "/voice/turn/cancel")
        result = cancel()
        self.assertEqual(calls, ["user_stop"])
        self.assertTrue(result["enabled"])
        self.assertTrue(result["voice_session"]["active"])
        self.assertEqual(result["voice_session"]["session_id"], session["session_id"])
        paths = {r.path for r in router.routes}
        self.assertTrue({"/voice/start", "/voice/stop", "/voice/status", "/voice/session/stop"} <= paths)


if __name__ == "__main__":
    unittest.main()
