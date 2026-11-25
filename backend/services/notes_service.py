"""Windows Sticky Notes («Записки») for Jarvis: read, search and create notes.

Reading uses a read-only SQLite connection to Sticky Notes' own database
(plum.sqlite); Jarvis never writes into that database.  New notes are created
through the Sticky Notes app itself (open app -> Ctrl+N -> paste), so they
sync to the Microsoft account exactly like notes typed by hand.

Contract: see services/command_contract.py.
"""

from __future__ import annotations

import os
import re
import sqlite3
import time
from pathlib import Path

from services.command_contract import CommandMatch, ask_slot, result

TRIGGER_PHRASES = (
    "создай заметку ...", "запиши заметку ...", "новая заметка ...", "добавь заметку ...",
    "какие у меня заметки", "прочитай мои заметки", "покажи заметки", "найди заметку про ...",
    "открой заметки", "открой записки",
)

PACKAGE = "Microsoft.MicrosoftStickyNotes_8wekyb3d8bbwe"
NOTES_PROCESS = "microsoft.notes.exe"


def _norm(text: str) -> str:
    value = " ".join(str(text or "").lower().replace("ё", "е").split())
    return re.sub(r"^(?:джарвис|jarvis)[,.!?\s]+", "", value).strip(" .!?")


def note_plain_text(raw: str) -> str:
    """Sticky Notes stores paragraphs as '\\id=<guid> text' lines."""
    lines = [re.sub(r"^\\id=[0-9a-fA-F-]+\s?", "", line) for line in str(raw or "").splitlines()]
    return " ".join(line.strip() for line in lines if line.strip())


class NotesService:
    def __init__(self, db_path: Path | None = None, windows=None, text_input=None, hotkey=None, launcher=None) -> None:
        self.db_path = Path(db_path) if db_path else (
            Path(os.environ.get("LOCALAPPDATA", "")) / "Packages" / PACKAGE / "LocalState" / "plum.sqlite")
        self._windows = windows
        self._text_input = text_input
        self._hotkey = hotkey
        self._launcher = launcher

    # -- reading ---------------------------------------------------------------
    def notes(self) -> list[dict]:
        if not self.db_path.is_file():
            return []
        connection = sqlite3.connect(self.db_path.as_uri() + "?mode=ro", uri=True, timeout=2)
        try:
            rows = connection.execute(
                "SELECT Id, Text, UpdatedAt FROM Note WHERE DeletedAt IS NULL ORDER BY UpdatedAt DESC"
            ).fetchall()
        finally:
            connection.close()
        return [{"id": row[0], "text": note_plain_text(row[1]), "updated": row[2]} for row in rows if note_plain_text(row[1])]

    # -- contract --------------------------------------------------------------
    def parse(self, text: str, *, channel: str = "voice") -> CommandMatch | None:
        g = _norm(text)
        match = re.fullmatch(r"(?:создай|запиши|добавь|сделай)\s+(?:новую\s+)?(?:заметку|записку)\s*[:,]?\s*(.+)|"
                             r"(?:новая\s+)?(?:заметка|записка)\s*[:,]\s*(.+)", g)
        if re.fullmatch(r"(?:создай|запиши|добавь|сделай)\s+(?:новую\s+)?(?:заметку|записку)", g):
            return CommandMatch("notes.add", {"text": ""})
        if match:
            body = (match.group(1) or match.group(2) or "").strip()
            # keep the user's original casing for the note body
            original = re.search(re.escape(body), str(text), re.IGNORECASE)
            return CommandMatch("notes.add", {"text": original.group(0) if original else body})
        if re.fullmatch(r"(?:какие\s+у\s+меня\s+(?:заметки|записки)|прочитай\s+(?:мои\s+)?(?:заметки|записки)|"
                        r"покажи\s+(?:мои\s+)?(?:заметки|записки)|сколько\s+у\s+меня\s+заметок)", g):
            return CommandMatch("notes.list")
        match = re.fullmatch(r"найди\s+(?:заметку|записку)\s+(?:про|о|об|с)\s+(.+)", g)
        if match:
            return CommandMatch("notes.find", {"query": match.group(1).strip()})
        if re.fullmatch(r"открой\s+(?:заметки|записки|sticky\s+notes)", g):
            return CommandMatch("notes.open")
        return None

    def handle(self, match: CommandMatch, *, chat_id: str = "", channel: str = "voice") -> dict:
        try:
            if match.id == "notes.list":
                items = self.notes()
                if not items:
                    return result("done", "Записок пока нет, сэр.")
                preview = "; ".join(item["text"][:80] for item in items[:3])
                more = f" Всего записок: {len(items)}." if len(items) > 3 else ""
                return result("done", f"Последние записки: {preview}.{more}")
            if match.id == "notes.find":
                query = match.params.get("query", "").lower()
                words = [w[:5] for w in query.split() if len(w) > 2]
                found = [i for i in self.notes() if all(w in i["text"].lower() for w in words)]
                if not found:
                    return result("done", f"Записку про «{query}» не нашёл, сэр.")
                return result("done", "Нашёл: " + "; ".join(item["text"][:160] for item in found[:2]) + ".")
            if match.id == "notes.open":
                self._open_app()
                return result("done", "Открываю записки.")
            if match.id == "notes.add":
                text = match.params.get("text", "") or match.params.get("what", "")
                if not str(text).strip():
                    return ask_slot("what", "notes.ask_text", "Что записать, сэр?")
                return self._add(text)
        except sqlite3.Error:
            return result("error", "Не удалось прочитать записки Windows.")
        return result("error", "Не понял команду заметок.")

    # -- creating through the app ------------------------------------------------
    def _open_app(self) -> None:
        if self._launcher is not None:
            self._launcher()
            return
        os.startfile("ms-stickynotes:")  # registered by the Sticky Notes app

    def _add(self, text: str) -> dict:
        text = text.strip()
        if not text:
            return result("done", "Что записать, сэр?")
        from services.window_control_service import WINDOW_CONTROL

        windows = self._windows or WINDOW_CONTROL
        self._open_app()
        window = windows.wait_for_window(process_names=(NOTES_PROCESS,), timeout=8.0)
        if window is None:
            return result("error", "Записки Windows не открылись. Проверьте, что приложение установлено.")
        if windows.activate(window).status == "FAILED":
            return result("error", "Не удалось переключиться на записки.")
        active = windows.active_window()
        if active is None or active.process_name != NOTES_PROCESS:
            # Never send keys to a window that is not Sticky Notes.
            return result("error", "Записки не стали активным окном, ничего не вводил.")
        self._press("ctrl", "n")
        time.sleep(0.8)
        if self._text_input is None:
            from services.text_input_service import TEXT_INPUT

            self._text_input = TEXT_INPUT
        inserted = self._text_input.insert(text)
        if inserted.status == "FAILED":
            return result("error", "Новая записка открылась, но текст вставить не удалось.")
        return result("done", "Записал в записки, сэр.")

    def _press(self, *keys: str) -> None:
        if self._hotkey is not None:
            self._hotkey(*keys)
            return
        import pyautogui

        pyautogui.hotkey(*keys)


NOTES = NotesService()
