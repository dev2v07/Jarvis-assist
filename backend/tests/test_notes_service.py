"""Windows Sticky Notes: read-only listing/search; creation only into the Notes window."""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from services.notes_service import NotesService, note_plain_text
from services.window_control_service import WindowActionResult, WindowInfo


def win(process):
    return WindowInfo(1, "Записки", 7, process, True, False, (0, 0, 10, 10), True)


class FakeWindows:
    def __init__(self, process):
        self.process = process

    def wait_for_window(self, **kwargs):
        return win("microsoft.notes.exe")

    def activate(self, window):
        return WindowActionResult("SUCCESS", "ok", window)

    def active_window(self):
        return win(self.process)


class FakeInput:
    def __init__(self):
        self.texts = []

    def insert(self, text):
        from services.text_input_service import TextInsertResult

        self.texts.append(text)
        return TextInsertResult("SUCCESS", "ok")


class NotesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "plum.sqlite"
        con = sqlite3.connect(self.db)
        con.execute("CREATE TABLE Note (Id varchar primary key, Text varchar, UpdatedAt bigint, DeletedAt bigint)")
        con.execute("INSERT INTO Note VALUES ('a', '\id=11-22 Купить молоко\n\id=33-44 и хлеб', 2, NULL)")
        con.execute("INSERT INTO Note VALUES ('b', '\id=55 Позвонить в сервис', 1, NULL)")
        con.execute("INSERT INTO Note VALUES ('c', '\id=66 удалённая', 3, 5)")
        con.commit()
        con.close()

    def tearDown(self):
        self.tmp.cleanup()

    def test_plain_text(self):
        self.assertEqual(note_plain_text("\id=ab-12 Первая\n\id=cd Вторая"), "Первая Вторая")

    def test_list_and_find_read_only(self):
        service = NotesService(self.db)
        listing = service.handle(service.parse("какие у меня заметки"))["text"]
        self.assertIn("Купить молоко и хлеб", listing)
        self.assertNotIn("удалённая", listing)
        self.assertIn("Позвонить в сервис", service.handle(service.parse("найди заметку про сервис"))["text"])

    def test_add_types_only_into_sticky_notes(self):
        keys, typed = [], FakeInput()
        service = NotesService(self.db, windows=FakeWindows("microsoft.notes.exe"), text_input=typed,
                               hotkey=lambda *k: keys.append(k), launcher=lambda: None)
        reply = service.handle(service.parse("Джарвис, создай заметку Купить Батарейки"))
        self.assertEqual(reply["text"], "Записал в записки, сэр.")
        self.assertEqual(keys, [("ctrl", "n")])
        self.assertEqual(typed.texts, ["Купить Батарейки"])

    def test_add_without_text_asks_for_slot(self):
        service = NotesService(self.db)
        reply = service.handle(service.parse("создай заметку"))
        self.assertEqual((reply["status"], reply["slot"]), ("needs_slot", "what"))

    def test_add_refuses_when_another_window_is_active(self):
        keys, typed = [], FakeInput()
        service = NotesService(self.db, windows=FakeWindows("chrome.exe"), text_input=typed,
                               hotkey=lambda *k: keys.append(k), launcher=lambda: None)
        self.assertEqual(service.handle(service.parse("создай заметку тест"))["status"], "error")
        self.assertEqual((keys, typed.texts), ([], []))


if __name__ == "__main__":
    unittest.main()
