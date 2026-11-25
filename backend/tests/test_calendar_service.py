"""Google Calendar commands with fake HTTP and token store (no network)."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from services.calendar_service import CalendarService

NOW = datetime(2026, 11, 25, 10, 0)


class FakeResponse:
    def __init__(self, data, ok=True):
        self._data, self.ok = data, ok

    def json(self):
        return self._data


class FakeHttp:
    def __init__(self):
        self.posts, self.gets = [], []

    def post(self, url, data=None, json=None, headers=None, timeout=None):
        self.posts.append((url, data, json))
        if "token" in url:
            return FakeResponse({"access_token": "A", "refresh_token": "R"})
        return FakeResponse({"id": "evt"})

    def get(self, url, headers=None, params=None, timeout=None):
        self.gets.append(params)
        return FakeResponse({"items": [{"summary": "Созвон", "start": {"dateTime": "2026-11-25T15:00:00+03:00"}}]})


class FakeStore:
    refresh = "R"

    def read_refresh_token(self):
        return self.refresh

    def write_tokens(self, access, refresh):
        self.refresh = refresh


class CalendarTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        Path(self.tmp.name, "google_calendar_client.json").write_text(
            json.dumps({"installed": {"client_id": "id", "client_secret": "s"}}), encoding="utf-8")
        self.http = FakeHttp()
        self.service = CalendarService(Path(self.tmp.name), http=self.http, clock=lambda: NOW)
        self.store = FakeStore()
        patcher = mock.patch.object(CalendarService, "_store", lambda _self: self.store)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def say(self, text):
        return self.service.handle(self.service.parse(text))

    def test_today_and_add(self):
        self.assertEqual(self.say("что у меня сегодня")["text"], "На сегодня: 15:00 — Созвон.")
        reply = self.say("добавь в календарь созвон с командой завтра в 15")
        self.assertEqual(reply["text"], "Добавил в календарь: созвон с командой, 26.11 в 15:00.")
        event = self.http.posts[-1][2]
        self.assertEqual(event["summary"], "созвон с командой")
        self.assertTrue(event["start"]["dateTime"].startswith("2026-11-26T15:00"))

    def test_not_connected_and_missing_client(self):
        self.store.refresh = None
        self.assertIn("ещё не подключён", self.say("что у меня завтра")["text"])
        Path(self.tmp.name, "google_calendar_client.json").unlink()
        self.assertIn("Сначала нужен ключ Google", self.say("подключи календарь")["text"])

    def test_parse_does_not_steal_other_phrases(self):
        for text in ("что у меня с компьютером", "расскажи про календарь майя"):
            self.assertIsNone(self.service.parse(text), text)


if __name__ == "__main__":
    unittest.main()
