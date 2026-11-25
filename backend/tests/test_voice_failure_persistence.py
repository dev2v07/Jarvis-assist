"""A voice turn that ends in an error must not look like a lost answer (A24-012).

The runtime is the microphone/TTS-free probe from the Phase 3.1 tests and a
temporary ChatStore; no device, provider or user database is touched.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

from services.chat_store import ChatStore
from services.voice_session_manager import VoiceSessionManager
from test_voice_persistence_phase31 import ROOT, PersistenceProbe


class VoiceFailurePersistenceTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.store = ChatStore(Path(self.tmp.name) / "state.db")
        self.store.create_session("voice", chat_id="chat-1")
        self.sessions = VoiceSessionManager()
        self.runtime = PersistenceProbe(ROOT, self.store, self.sessions)
        self.session = self.sessions.start(source="chat", chat_id="chat-1")

    def tearDown(self):
        self.sessions.stop()
        self.tmp.cleanup()

    def _rows(self):
        return [(r["role"], r["content"]) for r in self.store.list_messages("chat-1")]

    def test_unhandled_command_records_failure_instead_of_silence(self):
        fake = ModuleType("computer_control")
        fake.run_command = lambda _command: False
        fake.get_last_command_feedback = lambda: ""
        fake.has_pending_confirmation = lambda: False
        self.runtime._response_router.route = lambda _c: SimpleNamespace(
            kind="command", intent="open_folder"
        )
        with patch.dict(sys.modules, {"computer_control": fake}):
            self.runtime._handle_transcript("открой папку загрузки", turn_id="t-cmd")
        rows = self._rows()
        self.assertEqual([r[0] for r in rows], ["user", "assistant"])
        self.assertIn("Команда не выполнена", rows[1][1])
        self.assertTrue(self.runtime._last_error.startswith("command_action_missing"))
        # The user-visible text never carries the technical diagnostic.
        self.assertNotIn("command_action_missing", rows[1][1])

    def test_model_failure_in_conversation_worker_is_recorded(self):
        self.runtime._persist_voice_user("вопрос", turn_id="t-llm", chat_id="chat-1")
        self.runtime._knowledge_search_service = SimpleNamespace(
            context_bundle=lambda text, limit: {},
            answer=lambda text, history: None,
        )

        class _Broken:
            def __init__(self, *a, **k):
                pass

            async def chat_stream(self, _messages):
                raise ConnectionError("ollama down")
                yield ""  # pragma: no cover

        with patch("services.voice_runtime.LocalLLMService", _Broken, create=True), \
                patch("services.llm_service.LocalLLMService", _Broken):
            self.runtime._respond_conversationally(
                "вопрос", turn_id="t-llm", chat_id="chat-1",
                session_id=self.session["session_id"],
            )
        rows = self._rows()
        self.assertEqual([r[0] for r in rows], ["user", "assistant"])
        self.assertEqual(rows[1][1], "⚠ Не удалось получить ответ модели.")
        self.assertIsNotNone(self.store.get_message("voice:t-llm:assistant"))

    def test_failure_text_mapping_hides_internals(self):
        text = self.runtime._voice_failure_text
        self.assertEqual(text("conversation request superseded"), "")
        self.assertEqual(text("voice transcript: RuntimeError: x"), "")
        self.assertEqual(text(""), "")
        self.assertNotIn("Traceback", text("command: ValueError: secret path C:/x"))
        self.assertTrue(text("anything else").startswith("⚠"))

    def test_failure_is_not_written_to_a_replaced_session(self):
        self.runtime._persist_voice_user("вопрос", turn_id="t-old", chat_id="chat-1")
        self.sessions.stop(session_id=self.session["session_id"])
        self.runtime._last_error = "conversation request: TimeoutError"
        saved = self.runtime._persist_voice_failure(
            turn_id="t-old", chat_id="chat-1", session_id=self.session["session_id"]
        )
        self.assertFalse(saved)
        self.assertEqual([r[0] for r in self._rows()], ["user"])


if __name__ == "__main__":
    unittest.main()
