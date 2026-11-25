"""Behavioral tests for Phase 3.1 voice persistence and shared context."""

from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from services.chat_store import ChatStore
from services.voice_runtime import VoiceRuntime
from services.voice_session_manager import VoiceSessionManager

ROOT = Path(__file__).resolve().parents[1]


class PersistenceProbe(VoiceRuntime):
    """VoiceRuntime without microphone/TTS/network side effects."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.feedback = []
        self.early_handler_result = False
        self.smalltalk_path = None
        self.raise_in_dictation = False
        self.handler_saw_messages = None

    def _handle_dictation(self, command: str) -> bool:
        if self.raise_in_dictation:
            raise RuntimeError("dictation boom")
        if self.early_handler_result:
            self.handler_saw_messages = len(
                self._chat_store.list_messages(self._voice_chat_id() or "")
            )
            self._speak_feedback("Команда выполнена.")
            return True
        return False

    def _handle_telegram_contact(self, command: str) -> bool:
        return False

    def _handle_close_application(self, command: str) -> bool:
        return False

    def _handle_windows_tool(self, command: str) -> bool:
        return False

    def _handle_open_application(self, command: str) -> bool:
        return False

    def _smalltalk_wav_for(self, command: str):
        return self.smalltalk_path

    def _news_wav_for(self, command: str):
        return None

    def _say_wav(self, filename, wait_done=True):
        self._last_response = f"wav:{Path(str(filename)).name}"

    def _speak_feedback(self, text):
        self.feedback.append(str(text))
        self._last_response = str(text)


class VoicePersistencePhase31Tests(unittest.TestCase):
    def _make_runtime(self, temp_dir: str):
        store = ChatStore(Path(temp_dir) / "state.db")
        store.create_session("Phase 3.1", chat_id="chat-1")
        sessions = VoiceSessionManager()
        runtime = PersistenceProbe(ROOT, store, sessions)
        session = sessions.start(source="chat", chat_id="chat-1")
        runtime._response_router.route = lambda _command: SimpleNamespace(
            kind="conversation", intent=None
        )
        return store, sessions, runtime, session

    def test_early_handler_user_is_persisted_before_handler_runs(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store, sessions, runtime, session = self._make_runtime(temp_dir)
            runtime.early_handler_result = True
            try:
                runtime._handle_transcript("открой браузер", turn_id="turn-early")
                self.assertEqual(runtime.handler_saw_messages, 1)
                rows = store.list_messages("chat-1")
                self.assertEqual([row["role"] for row in rows], ["user", "assistant"])
                self.assertEqual(rows[0]["content"], "открой браузер")
                self.assertEqual(rows[1]["content"], "Команда выполнена.")
            finally:
                sessions.stop(session_id=session["session_id"])

    def test_smalltalk_uses_verified_canonical_text(self) -> None:
        expected = {
            "smalltalk_how_1.wav": "У меня всё в порядке, сэр, готов поддержать разговор.",
            "smalltalk_how_2.wav": "Работаю штатно, сэр. Слушаю вас и готов помочь.",
            "smalltalk_how_3.wav": "Я в норме, сэр. Чем займёмся?",
        }
        for filename, text in expected.items():
            with self.subTest(filename=filename), tempfile.TemporaryDirectory() as temp_dir:
                store, sessions, runtime, session = self._make_runtime(temp_dir)
                runtime.smalltalk_path = Path(filename)
                try:
                    runtime._handle_transcript("как дела", turn_id="turn-smalltalk")
                    rows = store.list_messages("chat-1")
                    self.assertEqual([row["role"] for row in rows], ["user", "assistant"])
                    self.assertEqual(rows[1]["content"], text)
                finally:
                    sessions.stop(session_id=session["session_id"])

    def test_two_identical_user_texts_are_two_turns(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store, sessions, runtime, session = self._make_runtime(temp_dir)
            runtime.early_handler_result = True
            try:
                runtime._handle_transcript("открой браузер", turn_id="turn-a")
                runtime._handle_transcript("открой браузер", turn_id="turn-b")
                rows = store.list_messages("chat-1")
                self.assertEqual(len(rows), 4)
                self.assertEqual(
                    [row["content"] for row in rows if row["role"] == "user"],
                    ["открой браузер", "открой браузер"],
                )
            finally:
                sessions.stop(session_id=session["session_id"])

    def test_repeated_callback_for_same_turn_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store, sessions, runtime, session = self._make_runtime(temp_dir)
            runtime.early_handler_result = True
            try:
                runtime._handle_transcript("открой браузер", turn_id="turn-same")
                runtime._handle_transcript("открой браузер", turn_id="turn-same")
                rows = store.list_messages("chat-1")
                self.assertEqual(len(rows), 2)
                self.assertIsNotNone(store.get_message("voice:turn-same:user"))
                self.assertIsNotNone(store.get_message("voice:turn-same:assistant"))
            finally:
                sessions.stop(session_id=session["session_id"])

    def test_handler_exception_leaves_user_without_false_assistant(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store, sessions, runtime, session = self._make_runtime(temp_dir)
            runtime.raise_in_dictation = True
            try:
                with self.assertRaises(RuntimeError):
                    runtime._handle_transcript("диктовка", turn_id="turn-error")
                rows = store.list_messages("chat-1")
                self.assertEqual([row["role"] for row in rows], ["user"])
                self.assertTrue(runtime._last_error.startswith("voice transcript:"))
            finally:
                sessions.stop(session_id=session["session_id"])

    def test_stopped_session_cannot_append_assistant_to_old_chat(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store, sessions, runtime, session = self._make_runtime(temp_dir)
            try:
                runtime._persist_voice_user(
                    "Вопрос", turn_id="turn-stop", chat_id="chat-1"
                )
                sessions.stop(session_id=session["session_id"])
                saved = runtime._persist_voice_assistant(
                    "Поздний ответ", turn_id="turn-stop", chat_id="chat-1"
                )
                self.assertFalse(saved)
                self.assertEqual(
                    [row["role"] for row in store.list_messages("chat-1")], ["user"]
                )
            finally:
                sessions.stop()

    def test_restart_restores_both_turns(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store, sessions, runtime, session = self._make_runtime(temp_dir)
            runtime.early_handler_result = True
            try:
                runtime._handle_transcript("открой браузер", turn_id="turn-restart")
            finally:
                sessions.stop(session_id=session["session_id"])
            reopened = ChatStore(Path(temp_dir) / "state.db")
            rows = reopened.list_messages("chat-1")
            self.assertEqual([row["role"] for row in rows], ["user", "assistant"])

    def test_conversation_queue_persists_user_before_worker(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store, sessions, runtime, session = self._make_runtime(temp_dir)
            try:
                runtime._handle_transcript("расскажи о погоде", turn_id="turn-queue")
                self.assertEqual(runtime._conversation_queue.qsize(), 1)
                rows = store.list_messages("chat-1")
                self.assertEqual([row["role"] for row in rows], ["user"])
                self.assertEqual(rows[0]["content"], "расскажи о погоде")
            finally:
                sessions.stop(session_id=session["session_id"])

    def test_shared_context_includes_text_and_voice(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store = ChatStore(Path(temp_dir) / "state.db")
            store.create_session("Shared", chat_id="chat-1")
            store.add_message(
                chat_id="chat-1", role="user", content="текстовый вопрос", source="chat"
            )
            store.add_message(
                chat_id="chat-1",
                role="assistant",
                content="текстовый ответ",
                source="chat",
            )
            store.add_message(
                chat_id="chat-1", role="user", content="голосовой вопрос", source="voice"
            )
            sessions = VoiceSessionManager()
            runtime = PersistenceProbe(ROOT, store, sessions)
            sessions.start(source="chat", chat_id="chat-1")
            try:
                runtime._load_conversation_context("chat-1", force=True)
                self.assertEqual(
                    [item["content"] for item in runtime._conversation_history],
                    ["текстовый вопрос", "текстовый ответ", "голосовой вопрос"],
                )
            finally:
                sessions.stop()

    def test_conversation_answer_is_persisted_with_turn_identity(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store, sessions, runtime, session = self._make_runtime(temp_dir)
            runtime._knowledge_search_service = SimpleNamespace(
                context_bundle=lambda text, limit: {},
                answer=lambda text, history: {"answer": "Ответ ассистента", "id": "k1"},
            )
            class _Queue:
                def put_latest(self, _text):
                    pass

            runtime._tts_queue = _Queue()
            runtime._tts_available = True
            runtime._enabled = False
            try:
                runtime._respond_conversationally(
                    "вопрос",
                    turn_id="turn-answer",
                    chat_id="chat-1",
                    session_id=session["session_id"],
                )
                rows = store.list_messages("chat-1")
                self.assertEqual([row["role"] for row in rows], ["assistant"])
                self.assertEqual(rows[0]["content"], "Ответ ассистента")
                self.assertIsNotNone(store.get_message("voice:turn-answer:assistant"))
            finally:
                sessions.stop(session_id=session["session_id"])

    def test_persistence_error_is_reported_and_does_not_create_assistant(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store, sessions, runtime, session = self._make_runtime(temp_dir)
            runtime.early_handler_result = True
            try:
                with unittest.mock.patch.object(
                    store,
                    "add_message_idempotent",
                    side_effect=RuntimeError("database unavailable"),
                ):
                    runtime._handle_transcript("открой браузер", turn_id="turn-db")
                self.assertIn("voice persistence", runtime._last_error)
                self.assertEqual(store.list_messages("chat-1"), [])
            finally:
                sessions.stop(session_id=session["session_id"])

    def test_context_force_refresh_sees_same_chat_text_update(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store = ChatStore(Path(temp_dir) / "state.db")
            store.create_session("Shared", chat_id="chat-1")
            sessions = VoiceSessionManager()
            runtime = PersistenceProbe(ROOT, store, sessions)
            sessions.start(source="chat", chat_id="chat-1")
            try:
                runtime._load_conversation_context("chat-1", force=True)
                self.assertEqual(runtime._conversation_history, [])
                store.add_message(
                    chat_id="chat-1", role="user", content="новый текст", source="chat"
                )
                runtime._load_conversation_context("chat-1", force=True)
                self.assertEqual(
                    runtime._conversation_history,
                    [{"role": "user", "content": "новый текст"}],
                )
            finally:
                sessions.stop()


class ChatStoreIdempotencyTests(unittest.TestCase):
    def test_same_message_id_is_inserted_once(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store = ChatStore(Path(temp_dir) / "state.db")
            first, inserted_first = store.add_message_idempotent(
                chat_id="default",
                role="user",
                content="один",
                message_id="voice:turn:user",
                source="voice",
            )
            second, inserted_second = store.add_message_idempotent(
                chat_id="default",
                role="user",
                content="другой",
                message_id="voice:turn:user",
                source="voice",
            )
            self.assertTrue(inserted_first)
            self.assertFalse(inserted_second)
            self.assertEqual(first["id"], second["id"])
            self.assertEqual(second["content"], "один")
            self.assertEqual(len(store.list_messages("default")), 1)

    def test_different_ids_keep_identical_text(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store = ChatStore(Path(temp_dir) / "state.db")
            store.add_message_idempotent(
                chat_id="default",
                role="user",
                content="повтор",
                message_id="voice:a:user",
                source="voice",
            )
            store.add_message_idempotent(
                chat_id="default",
                role="user",
                content="повтор",
                message_id="voice:b:user",
                source="voice",
            )
            self.assertEqual(len(store.list_messages("default")), 2)


if __name__ == "__main__":
    unittest.main()
