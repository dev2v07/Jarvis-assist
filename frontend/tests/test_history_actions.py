"""Chat history page: search, archive view and per-row actions."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[1]
if str(FRONTEND) not in sys.path:
    sys.path.insert(0, str(FRONTEND))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel, QLineEdit, QListWidget, QPushButton, QToolButton, QWidget  # noqa: E402

from features.chat.sessions import ChatSessionsMixin  # noqa: E402

SESSIONS = [
    {"id": "default", "title": "JARVIS CHAT"},
    {"id": "a", "title": "Голосовой разговор", "pinned": True},
    {"id": "b", "title": "Рецепт борща"},
    {"id": "c", "title": "Старый проект", "archived": True},
]


class _Owner(QWidget, ChatSessionsMixin):
    def __init__(self):
        super().__init__()
        self.history_list = QListWidget(self)
        self.history_hint = QLabel(self)
        self.history_search = QLineEdit(self)
        self.history_archive_toggle = QPushButton(self)
        self.history_archive_toggle.setCheckable(True)
        self.current_chat_id = "default"
        self.ops = []
        self.reloaded = 0

    def _run_session_operation(self, operation, chat_id, **kwargs):
        self.ops.append((operation, chat_id, kwargs.get("params")))
        if kwargs.get("on_success"):
            kwargs["on_success"]({"archived": True})
        return True

    def load_history_sessions(self):
        self.reloaded += 1

    def load_chat_sessions(self):
        pass

    def _remove_chat_item(self, chat_id):
        pass

    def titles(self):
        return [self.history_list.itemWidget(self.history_list.item(i)).label.text()
                for i in range(self.history_list.count())]

    def buttons(self, row):
        return {b.text(): b for b in self.history_list.itemWidget(self.history_list.item(row)).findChildren(QToolButton)}


class HistoryActionsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.owner = _Owner()
        self.owner._history_sessions = list(SESSIONS)
        self.owner.render_history_sessions()

    def test_active_view_hides_archive_and_search_filters(self):
        self.assertEqual(self.owner.titles(), ["JARVIS CHAT", "Голосовой разговор", "Рецепт борща"])
        self.owner.history_search.setText("БОРЩ")
        self.owner.render_history_sessions()
        self.assertEqual(self.owner.titles(), ["Рецепт борща"])
        self.owner.history_search.setText("нет такого")
        self.owner.render_history_sessions()
        self.assertEqual(self.owner.history_hint.text(), "Ничего не найдено")

    def test_archive_view_and_restore(self):
        self.owner.history_archive_toggle.setChecked(True)
        self.owner.render_history_sessions()
        self.assertEqual(self.owner.titles(), ["Старый проект"])
        self.owner.buttons(0)["Вернуть"].click()
        self.assertEqual(self.owner.ops[-1][:2], ("session-archive", "c"))
        self.assertEqual(self.owner.reloaded, 1)

    def test_default_chat_has_no_destructive_actions(self):
        self.assertEqual(self.owner.buttons(0), {})
        self.assertEqual(set(self.owner.buttons(2)), {"Переименовать", "В архив", "Удалить"})

    def test_archive_from_active_view(self):
        self.owner.buttons(2)["В архив"].click()
        self.assertEqual(self.owner.ops[-1][:2], ("session-archive", "b"))


if __name__ == "__main__":
    unittest.main()
