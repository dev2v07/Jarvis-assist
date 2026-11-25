"""Regression tests for new-chat creation and chat switching after the split."""

from __future__ import annotations

import unittest

from PySide6.QtWidgets import QApplication, QListWidgetItem, QPlainTextEdit, QWidget

from frontend.jarvis_ui import JarvisUI


class _Page:
    def __init__(self):
        self.index = None

    def setCurrentIndex(self, index):
        self.index = index

    def currentIndex(self):
        return self.index


class _PageHost:
    def __init__(self):
        self.page = self

    def runJavaScript(self, _script):
        pass


class _Composer:
    def __init__(self):
        self.message_input = QPlainTextEdit()
        self.sending = None

    def set_sending(self, sending, _message=None):
        self.sending = sending


class _ChatView:
    def __init__(self):
        self.page = lambda: _PageHost()


class _ChatFlowProbe(QWidget):
    create_new_chat = JarvisUI.create_new_chat
    select_chat_item = JarvisUI.select_chat_item

    def __init__(self):
        super().__init__()
        self.current_chat_id = "default"
        self.pages = _Page()
        self.composer = _Composer()
        self.chat_view = _ChatView()
        self.accent_hex = "#00AAFF"
        self._unread_chat_ids = set()
        self.loaded_history = []
        self.model_loads = 0
        self.header_hidden = []

    def _stop_voice_chat_before_switch(self, _chat_id):
        pass

    def _refresh_active_chat_visuals(self):
        pass

    def set_settings_header_visible(self, visible):
        self.header_hidden.append(visible)

    def load_chat_model(self):
        self.model_loads += 1

    def load_chat_history(self):
        self.loaded_history.append(self.current_chat_id)


class _Menu:
    def __init__(self):
        self.current_row = 0

    def row(self, _item):
        return 1

    def currentRow(self):
        return self.current_row


class _NavProbe(QWidget):
    on_menu_row_changed = JarvisUI.on_menu_row_changed
    on_menu_item_clicked = JarvisUI.on_menu_item_clicked

    def __init__(self):
        super().__init__()
        self.menu = _Menu()
        self.pages = _Page()
        self.created = 0
        self.headers = []

    def _stop_voice_mode_for_navigation(self, _reason):
        pass

    def create_new_chat(self):
        self.created += 1

    def set_settings_header_visible(self, visible):
        self.headers.append(visible)


class _Settings:
    def value(self, _key, default=None):
        return default


class _SendProbe(QWidget):
    send_command = JarvisUI.send_command
    _set_chat_status_override = JarvisUI._set_chat_status_override

    def __init__(self):
        super().__init__()
        self.current_chat_id = "chat-a"
        self.composer = _Composer()
        self.ui_settings = _Settings()
        self._chat_request_in_flight = False
        self._chat_request_local_id = None
        self._chat_request_display_text = ""
        self._chat_request_chat_id = ""
        self._recent_chat_sequence = 0
        self._recent_chat_activity = {}
        self._chat_overlay_generation = 0
        self._network_requests = []
        self._chat_status_override = None

    def add_message(self, text, user, attachments=None, status=""):
        return "local-1"

    def load_chat_sessions(self):
        pass

    def _set_text_turn_overlay_state(self, _state, duration_ms=0):
        pass

    def _set_chat_status_dot(self, _color, _tooltip):
        pass

    def _run_network_operation(self, operation, callback, error_callback, **kwargs):
        self._network_requests.append((operation, callback, error_callback, kwargs))

    def _chat_request_finished(self, _data):
        pass

    def _chat_request_failed(self, _error):
        pass

    def _start_runtime_delta_worker(self):
        pass


class ChatFlowRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_new_chat_creates_a_unique_draft_and_switches_page(self):
        probe = _ChatFlowProbe()
        probe.create_new_chat()
        first = probe.current_chat_id
        self.assertTrue(first.startswith("draft_"))
        self.assertEqual(probe.pages.index, 1)
        self.assertEqual(probe.composer.message_input.toPlainText(), "")
        self.assertEqual(probe.model_loads, 1)
        probe.create_new_chat()
        self.assertNotEqual(probe.current_chat_id, first)
        self.assertTrue(probe.current_chat_id.startswith("draft_"))

    def test_repeated_click_on_selected_new_chat_creates_another_chat(self):
        probe = _NavProbe()
        item = object()
        probe.on_menu_row_changed(1)
        self.assertEqual(probe.created, 1)
        probe.on_menu_item_clicked(item)
        self.assertEqual(probe.created, 1, "the same click must not create twice")
        probe._last_new_chat_row_change = 0.0
        probe.on_menu_item_clicked(item)
        self.assertEqual(probe.created, 2, "a new click must create a new chat")

    def test_selecting_chat_restores_that_chat_id_and_history(self):
        probe = _ChatFlowProbe()
        item = QListWidgetItem("A")
        item.setData(256, "chat-a")
        probe.select_chat_item(item)
        self.assertEqual(probe.current_chat_id, "chat-a")
        self.assertEqual(probe.loaded_history[-1], "chat-a")
        self.assertEqual(probe.pages.index, 1)

    def test_send_command_uses_current_chat_and_one_network_request(self):
        probe = _SendProbe()
        probe.composer.message_input.setPlainText("Проверка")
        probe.send_command()
        self.assertEqual(len(probe._network_requests), 1)
        operation, _callback, _error, kwargs = probe._network_requests[0]
        self.assertEqual(operation, "chat-send")
        self.assertEqual(kwargs["payload"]["chat_id"], "chat-a")
        self.assertEqual(kwargs["payload"]["message"], "Проверка")
        self.assertTrue(probe._chat_request_in_flight)
