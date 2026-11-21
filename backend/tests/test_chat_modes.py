"""Chat session mode contract checks (JAR-API-05).

The store owns the per-session mode; ``/chat`` reads it by ``chat_id``.  These
tests use a temporary database and never touch the user's state file.
"""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from services.chat_store import ChatStore, normalize_session_mode

MAIN_SOURCE = (Path(__file__).resolve().parents[1] / "main.py").read_text(encoding="utf-8")
SESSION_SOURCE = (
    Path(__file__).resolve().parents[1] / "api" / "routers" / "chat_sessions.py"
).read_text(encoding="utf-8")
CHAT_SOURCE = (
    Path(__file__).resolve().parents[1] / "api" / "routers" / "chat.py"
).read_text(encoding="utf-8")


class ChatModeStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="chat-modes-")
        self.addCleanup(self._tmp.cleanup)
        self.path = Path(self._tmp.name) / "state.db"
        self.store = ChatStore(self.path)

    def test_new_session_has_no_mode(self) -> None:
        session = self.store.create_session("Обычный чат")

        self.assertIsNone(self.store.get_session_mode(session["id"]))
        self.assertIsNone(self.store.get_session(session["id"])["mode"])

    def test_supported_mode_roundtrip_and_persistence(self) -> None:
        session = self.store.create_session("Самообучение Jarvis")
        self.store.add_message(chat_id=session["id"], role="user", content="материал")

        updated = self.store.set_session_mode(session["id"], "SELF_LEARNING")

        self.assertEqual(updated["mode"], "SELF_LEARNING")
        self.assertEqual(self.store.get_session_mode(session["id"]), "SELF_LEARNING")
        reopened = ChatStore(self.path)
        self.assertEqual(reopened.get_session_mode(session["id"]), "SELF_LEARNING")
        self.assertEqual(reopened.get_session(session["id"])["mode"], "SELF_LEARNING")
        listed = {row["id"]: row for row in reopened.list_sessions()}
        self.assertEqual(listed[session["id"]]["mode"], "SELF_LEARNING")

    def test_mode_is_normalized(self) -> None:
        session = self.store.create_session("Чат")

        self.store.set_session_mode(session["id"], "  self_learning ")

        self.assertEqual(self.store.get_session_mode(session["id"]), "SELF_LEARNING")
        self.assertEqual(normalize_session_mode("Self_Learning"), "SELF_LEARNING")

    def test_unknown_mode_is_rejected_and_state_is_unchanged(self) -> None:
        session = self.store.create_session("Чат")

        with self.assertRaises(ValueError) as caught:
            self.store.set_session_mode(session["id"], "UNKNOWN_MODE")

        self.assertIn("Unsupported chat mode", str(caught.exception))
        self.assertIsNone(self.store.get_session_mode(session["id"]))

    def test_game_mode_is_supported_and_persists(self) -> None:
        session = self.store.create_session("GAME COACH")

        updated = self.store.set_session_mode(session["id"], "game")

        self.assertEqual(updated["mode"], "GAME")
        self.assertEqual(self.store.get_session_mode(session["id"]), "GAME")
        self.assertEqual(normalize_session_mode("Game"), "GAME")

    def test_mode_can_be_cleared(self) -> None:
        session = self.store.create_session("Чат")
        self.store.set_session_mode(session["id"], "SELF_LEARNING")

        cleared = self.store.set_session_mode(session["id"], None)

        self.assertIsNone(cleared["mode"])
        self.assertIsNone(self.store.get_session_mode(session["id"]))

    def test_mode_missing_session_returns_none(self) -> None:
        self.assertIsNone(self.store.set_session_mode("missing-chat", "SELF_LEARNING"))

    def test_mode_survives_messages_and_history_clear(self) -> None:
        session = self.store.create_session("Самообучение")
        self.store.set_session_mode(session["id"], "SELF_LEARNING")
        self.store.add_message(chat_id=session["id"], role="user", content="привет")
        self.store.add_message(chat_id=session["id"], role="assistant", content="ответ")

        self.assertTrue(self.store.clear_history(session["id"]))

        self.assertEqual(self.store.list_messages(session["id"]), [])
        self.assertEqual(self.store.get_session_mode(session["id"]), "SELF_LEARNING")

    def test_histories_do_not_mix_between_sessions(self) -> None:
        first = self.store.create_session("Первый")
        second = self.store.create_session("Второй")
        self.store.add_message(chat_id=first["id"], role="user", content="сообщение 1")
        self.store.add_message(chat_id=second["id"], role="user", content="сообщение 2")

        self.assertEqual([row["content"] for row in self.store.list_messages(first["id"])], ["сообщение 1"])
        self.assertEqual([row["content"] for row in self.store.list_messages(second["id"])], ["сообщение 2"])

        self.store.clear_history(first["id"])

        self.assertEqual(self.store.list_messages(first["id"]), [])
        self.assertEqual([row["content"] for row in self.store.list_messages(second["id"])], ["сообщение 2"])

    def test_delete_session_removes_mode(self) -> None:
        session = self.store.create_session("Самообучение")
        self.store.set_session_mode(session["id"], "SELF_LEARNING")

        self.assertTrue(self.store.delete_session(session["id"]))

        conn = sqlite3.connect(self.path)
        try:
            rows = conn.execute(
                "SELECT COUNT(*) FROM chat_session_modes WHERE chat_id=?", (session["id"],)
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(rows[0], 0)

    def test_legacy_title_binding_does_not_overwrite_existing_mode(self) -> None:
        session = self.store.create_session("Самообучение")
        conn = sqlite3.connect(self.path)
        try:
            conn.execute(
                "INSERT INTO chat_session_modes(chat_id, mode) VALUES(?, 'GAME')",
                (session["id"],),
            )
            conn.commit()
        finally:
            conn.close()

        bound = self.store.bind_session_mode_by_title("Самообучение", "SELF_LEARNING")

        self.assertEqual(bound["id"], session["id"])
        self.assertEqual(self.store.get_session_mode(session["id"]), "GAME")

    def test_legacy_title_binding_fills_missing_mode(self) -> None:
        session = self.store.create_session("Самообучение Jarvis")

        bound = self.store.bind_session_mode_by_title("Самообучение Jarvis", "SELF_LEARNING")

        self.assertEqual(bound["mode"], "SELF_LEARNING")


class ChatModeWiringTests(unittest.TestCase):
    """Static checks: no side effects and no Knowledge Library inside /chat."""

    def test_chat_reads_mode_from_the_session_store(self) -> None:
        start = CHAT_SOURCE.index("async def chat(req: ChatRequest):")
        end = CHAT_SOURCE.index("return router, chat", start)
        body = CHAT_SOURCE[start:end]
        self.assertIn("chat_store.get_session_mode(req.chat_id)", body)
        self.assertIn("SelfLearningService.mode", body)

    def test_chat_does_not_call_the_knowledge_library(self) -> None:
        start = CHAT_SOURCE.index("async def chat(req: ChatRequest):")
        end = CHAT_SOURCE.index("return router, chat", start)
        body = CHAT_SOURCE[start:end]
        for forbidden in ("knowledge_search_service", "knowledge_index_service", "offline_knowledge_service"):
            self.assertNotIn(forbidden, body)

    def test_session_api_can_set_and_clear_the_mode(self) -> None:
        create_start = SESSION_SOURCE.index("def create_chat_session(payload: ChatSessionRequest):")
        create_end = SESSION_SOURCE.index("@router.patch", create_start)
        create_body = SESSION_SOURCE[create_start:create_end]
        self.assertIn("set_session_mode", create_body)
        self.assertIn("HTTPException(status_code=400", create_body)

        patch_start = SESSION_SOURCE.index("def rename_chat_session(chat_id: str, payload: ChatSessionRequest):")
        patch_end = SESSION_SOURCE.index("@router.post", patch_start)
        patch_body = SESSION_SOURCE[patch_start:patch_end]
        self.assertIn('"mode" in payload.model_fields_set', patch_body)
        self.assertIn("set_session_mode", patch_body)
        self.assertIn("HTTPException(status_code=400", patch_body)
        self.assertIn('"title" in payload.model_fields_set', patch_body)


if __name__ == "__main__":
    unittest.main()
