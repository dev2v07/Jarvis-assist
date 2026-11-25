"""/voice/start must not leave orphan chats behind (A24-011).

Uses a temporary ChatStore and a fake runtime; no microphone is opened.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing
import tempfile
import unittest
from pathlib import Path

from fastapi import HTTPException

from api.routers.voice import VoiceStartRequest, create_voice_router
from services.chat_store import ChatStore
from services.voice_session_manager import VoiceSessionManager


class _FakeRuntime:
    def __init__(self):
        self.enabled = False
        self.starts = 0

    def status(self):
        return {"enabled": self.enabled}

    def set_device(self, _index):
        pass

    def start(self):
        self.enabled = True
        self.starts += 1
        return self.status()

    def set_microphone_enabled(self, _enabled):
        return self.status()

    def stop(self):
        self.enabled = False
        return self.status()


class VoiceStartRouterTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db_path = Path(self.tmp.name) / "state.sqlite3"
        self.store = ChatStore(self.db_path)
        self.sessions = VoiceSessionManager()
        self.runtime = _FakeRuntime()
        router = create_voice_router(
            chat_store=self.store,
            voice_sessions=self.sessions,
            voice_runtime=self.runtime,
            voice_models_status=lambda: {},
            select_voice_model=lambda _m: {},
            local_response_service=None,
            offline_knowledge_service=None,
        )
        self.start = next(r.endpoint for r in router.routes if r.path == "/voice/start")

    def tearDown(self):
        self.tmp.cleanup()

    def _voice_chats(self):
        # Read the table directly: list_sessions() hides chats without messages,
        # which is exactly what an orphan chat looks like.
        with closing(sqlite3.connect(self.db_path)) as conn:
            return conn.execute(
                "SELECT id FROM chat_sessions WHERE title = ?", ("Голосовой разговор",)
            ).fetchall()

    def test_repeated_widget_start_reuses_the_running_session(self):
        first = self.start(VoiceStartRequest(source="widget"))
        second = self.start(VoiceStartRequest(source="widget"))
        self.assertEqual(first["voice_session"]["chat_id"], second["voice_session"]["chat_id"])
        self.assertEqual(len(self._voice_chats()), 1)
        self.assertEqual(self.runtime.starts, 1)

    def test_conflict_does_not_create_an_orphan_chat(self):
        chat = self.store.create_session("Мой чат")
        self.start(VoiceStartRequest(source="chat", chat_id=str(chat["id"])))
        with self.assertRaises(HTTPException) as ctx:
            self.start(VoiceStartRequest(source="widget"))
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertEqual(self._voice_chats(), [])

    def test_chat_source_requires_existing_chat(self):
        with self.assertRaises(HTTPException) as ctx:
            self.start(VoiceStartRequest(source="chat", chat_id="missing"))
        self.assertEqual(ctx.exception.status_code, 404)
        self.assertIsNone(self.sessions.active)


if __name__ == "__main__":
    unittest.main()
