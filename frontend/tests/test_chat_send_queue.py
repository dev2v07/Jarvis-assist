"""Two quick sends must both reach the backend, each in its own chat."""

from __future__ import annotations

import unittest

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication

from frontend.jarvis_ui import JarvisUI
from frontend.tests.test_chat_flow import _SendProbe


class _QueueProbe(_SendProbe):
    _chat_request_done = JarvisUI._chat_request_done

    def __init__(self):
        super().__init__()
        self.rendered = []

    def add_message(self, text, user, attachments=None, status=""):
        self.rendered.append((self.current_chat_id, text, user))
        return f"local-{len(self.rendered)}"


class ChatSendQueueTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def _drain(self):
        for _ in range(5):
            QCoreApplication.processEvents()

    def test_second_message_during_generation_is_not_lost(self):
        probe = _QueueProbe()
        probe.send_command("первое")
        probe.send_command("второе")
        self.assertEqual(len(probe._network_requests), 1, "one turn at a time")
        probe._chat_request_done()
        self._drain()
        messages = [r[3]["payload"]["message"] for r in probe._network_requests]
        self.assertEqual(messages, ["первое", "второе"])

    def test_queued_message_keeps_its_chat_after_switch(self):
        probe = _QueueProbe()
        probe.send_command("в чат A")
        probe.send_command("тоже в чат A")
        probe.current_chat_id = "chat-b"
        probe._chat_request_done()
        self._drain()
        second = probe._network_requests[1][3]["payload"]
        self.assertEqual(second["chat_id"], "chat-a")
        # Nothing from chat A is painted into the now-open chat B.
        self.assertFalse(any(chat == "chat-b" for chat, _t, _u in probe.rendered))

    def test_message_sent_right_after_cancel_is_delivered(self):
        probe = _QueueProbe()
        probe.send_command("долгий вопрос")
        # «Стоп» resets the composer immediately, but the turn is still
        # closing on the backend (in-flight until the cancel response).
        probe._chat_request_cancelled = True
        probe.send_command("новый вопрос")
        probe._chat_request_done()
        self._drain()
        self.assertEqual(
            [r[3]["payload"]["message"] for r in probe._network_requests],
            ["долгий вопрос", "новый вопрос"],
        )


if __name__ == "__main__":
    unittest.main()
