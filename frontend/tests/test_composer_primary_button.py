"""ChatGPT-style primary button: send with a draft, voice chat when empty."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[1]
if str(FRONTEND) not in sys.path:
    sys.path.insert(0, str(FRONTEND))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from chat_composer import ChatComposer  # noqa: E402


class ComposerPrimaryButtonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.composer = ChatComposer(FRONTEND / "assets" / "CHAT", "#00aaff")
        self.events = []
        self.composer.send_requested.connect(lambda text, _att: self.events.append(("send", text)))
        self.composer.voice_chat_requested.connect(lambda: self.events.append(("voice",)))
        self.composer.voice_chat_stop_requested.connect(lambda: self.events.append(("voice_stop",)))
        self.composer.cancel_requested.connect(lambda: self.events.append(("cancel",)))

    def test_headphones_button_is_hidden(self):
        self.composer.show()
        self.assertFalse(self.composer.voice_chat_button.isVisible())
        self.assertTrue(self.composer.voice_button.isVisible())  # dictation stays
        self.assertTrue(self.composer.emote_button.isVisible())

    def test_empty_draft_starts_voice_chat(self):
        self.assertEqual(self.composer._primary_mode, "voice")
        self.assertEqual(self.composer.send_button.toolTip(), "Начать голосовой разговор")
        self.composer.send_button.click()
        self.assertEqual(self.events, [("voice",)])

    def test_text_turns_it_into_send(self):
        self.composer.message_input.setPlainText("Привет")
        self.assertEqual(self.composer._primary_mode, "send")
        self.composer.send_button.click()
        self.assertEqual(self.events, [("send", "Привет")])
        self.assertEqual(self.composer._primary_mode, "voice")  # draft cleared

    def test_active_voice_chat_and_sending_show_stop(self):
        self.composer.set_voice_chat_active(True)
        self.assertEqual(self.composer._primary_mode, "voice_stop")
        self.composer.send_button.click()
        self.assertEqual(self.events[-1], ("voice_stop",))
        self.composer.set_voice_chat_active(False)
        self.composer.set_sending(True)
        self.assertEqual(self.composer._primary_mode, "stop")
        self.composer.send_button.click()
        self.assertEqual(self.events[-1], ("cancel",))
        self.composer.set_sending(False)
        self.assertEqual(self.composer._primary_mode, "voice")


if __name__ == "__main__":
    unittest.main()
