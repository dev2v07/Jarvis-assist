"""Behavioral regressions for A24-001 (chat menu) and A24-002 (cancel failure).

Earlier "contract" tests only searched the source text, so a missing import
(``BASE_DIR``, ``_ui_trace``) passed while the real slot raised NameError.
These tests execute the actual methods under an offscreen QApplication.
"""

from __future__ import annotations

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication, QListWidget, QListWidgetItem, QMenu, QWidget

from features.chat.controller import ChatControllerMixin
from features.chat.sessions import ChatSessionsMixin


class _MenuHost(ChatSessionsMixin, QWidget):
    accent_hex = "#00aaff"

    def __init__(self):
        QWidget.__init__(self)
        self.chats_list = QListWidget(self)
        self.calls = []

    def pin_chat(self, item):
        self.calls.append(("pin", item.data(Qt.ItemDataRole.UserRole)))

    def delete_chat(self, item):
        self.calls.append(("delete", item.data(Qt.ItemDataRole.UserRole)))


class _Page:
    def __init__(self):
        self.scripts = []

    def runJavaScript(self, script):
        self.scripts.append(script)


class _View:
    def __init__(self):
        self._page = _Page()

    def page(self):
        return self._page


class _Composer:
    def __init__(self):
        self.states = []

    def set_sending(self, sending, message=""):
        self.states.append((sending, message))


class _CancelHost(ChatControllerMixin):
    def __init__(self):
        self._chat_request_turn_id = "turn-1"
        self._chat_request_in_flight = True
        self._chat_request_processing_id = "proc-1"
        self.composer = _Composer()
        self.chat_view = _View()
        self.status = []
        self.operations = []

    def _stop_runtime_delta_worker(self):
        pass

    def _set_chat_status_dot(self, color, tooltip):
        self.status.append((color, tooltip))

    def _run_network_operation(self, operation, on_success, on_failure, **kwargs):
        self.operations.append((operation, on_success, on_failure, kwargs))


class ChatMenuRuntimeTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def _host_with_item(self):
        host = _MenuHost()
        item = QListWidgetItem("Чат")
        item.setData(Qt.ItemDataRole.UserRole, "chat-1")
        host.chats_list.addItem(item)
        host.chats_list.resize(200, 200)
        pos = host.chats_list.visualItemRect(item).center()
        return host, item, pos

    def _with_menu(self, choose):
        """Replace only QMenu.exec (modal loop) in the sessions module."""
        executed = []

        class _FakeMenu(QMenu):
            def exec(self, *_args):
                executed.append(self)
                return choose(self)

        return patch("features.chat.sessions.QMenu", _FakeMenu), executed

    def test_chat_menu_opens_without_name_error(self):
        host, _item, pos = self._host_with_item()
        patcher, executed = self._with_menu(lambda _menu: None)
        with patcher:
            host.chat_menu(pos, host.chats_list)
        self.assertEqual(len(executed), 1)
        labels = [a.text() for a in executed[0].actions()]
        self.assertEqual(
            labels,
            ["Закрепить", "Переименовать", "Очистить историю", "Архивировать", "Удалить"],
        )
        self.assertEqual(host.calls, [])

    def test_chat_menu_dispatches_selected_action(self):
        host, _item, pos = self._host_with_item()
        patcher, _executed = self._with_menu(
            lambda menu: next(a for a in menu.actions() if a.text() == "Закрепить")
        )
        with patcher:
            host.chat_menu(pos, host.chats_list)
        self.assertEqual(host.calls, [("pin", "chat-1")])

    def test_menu_on_empty_area_does_nothing(self):
        host = _MenuHost()
        patcher, executed = self._with_menu(lambda _menu: None)
        with patcher:
            host.chat_menu(QPoint(5, 5), host.chats_list)
        self.assertEqual(executed, [])


class CancelFailureRuntimeTest(unittest.TestCase):

    def test_failed_cancel_shows_red_status_instead_of_crashing(self):
        host = _CancelHost()
        host.cancel_chat_request()
        operation, _ok, failed, kwargs = host.operations[-1]
        self.assertEqual(operation, "chat-cancel")
        self.assertEqual(kwargs["params"], {"turn_id": "turn-1"})
        failed("HTTP 500")
        self.assertEqual(host.status[-1], ("#ff3b4d", "Не удалось остановить ответ"))
        self.assertIn("removeMessage", host.chat_view.page().scripts[-1])


if __name__ == "__main__":
    unittest.main()
