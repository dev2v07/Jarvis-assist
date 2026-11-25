"""A fresh install gets the pinned «Самообучение Jarvis» chat; existing ones are kept."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from services.chat_store import ChatStore


class SelfLearningDefaultChatTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = ChatStore(Path(self.tmp.name) / "state.sqlite3")

    def tearDown(self):
        self.tmp.cleanup()

    def test_fresh_install_creates_pinned_visible_chat(self):
        session = self.store.ensure_mode_session("SELF_LEARNING", "Самообучение Jarvis", "self_learning")
        self.assertEqual(session["mode"], "SELF_LEARNING")
        self.assertTrue(session["pinned"])
        listed = {row["id"]: row for row in self.store.list_sessions()}
        self.assertIn("self_learning", listed)  # visible although it has no messages yet
        again = self.store.ensure_mode_session("SELF_LEARNING", "Самообучение Jarvis", "self_learning")
        self.assertEqual(again["id"], "self_learning")
        self.assertEqual(sum(1 for row in self.store.list_sessions() if row.get("mode") == "SELF_LEARNING"), 1)

    def test_existing_self_learning_chat_is_kept(self):
        own = self.store.create_session("Самообучение Jarvis")
        self.store.set_session_mode(own["id"], "SELF_LEARNING")
        session = self.store.ensure_mode_session("SELF_LEARNING", "Самообучение Jarvis", "self_learning")
        self.assertEqual(session["id"], own["id"])
        self.assertIsNone(self.store.get_session("self_learning"))

    def test_ordinary_empty_chats_stay_hidden(self):
        self.store.create_session("Пустой")
        self.assertEqual([row["id"] for row in self.store.list_sessions()], ["default"] if self.store.get_session("default") else [])


if __name__ == "__main__":
    unittest.main()
