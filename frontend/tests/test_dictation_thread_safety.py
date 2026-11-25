"""Dictation results must be applied in the GUI thread (crash 0xC0000005, 24.11).

The real crash: ``insert_transcript`` ran inside the dictation QThread and
touched QTextEdit off the GUI thread.  The bug only shows up with the real
``JarvisUI`` window (a stripped-down probe delivered the slot correctly), so
this test builds the real window with an isolated INI settings file, replaces
only the microphone worker with a fake that emits from its own QThread, and
records which thread applied the transcript.
"""

from __future__ import annotations

import os
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from PySide6.QtCore import QObject, Signal, Slot
from PySide6.QtWidgets import QApplication


class _FakeWorker(QObject):
    recognized = Signal(str)
    failed = Signal(str)
    cancelled = Signal()
    state_changed = Signal(str)
    level_changed = Signal(float)
    finished = Signal()

    def __init__(self, *_args):
        super().__init__()

    @Slot()
    def run(self):
        self.state_changed.emit("Запись…")
        self.level_changed.emit(0.5)
        time.sleep(0.1)
        self.recognized.emit("привет джарвис")
        self.finished.emit()

    def request_stop(self):
        pass


class DictationThreadSafetyTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.env = patch.dict(os.environ, {
            "JARVIS_UI_SETTINGS_FILE": os.path.join(cls.tmp.name, "ui.ini"),
        })
        cls.env.start()
        cls.app = QApplication.instance() or QApplication([])
        from frontend.jarvis_ui import JarvisUI

        cls.window = JarvisUI()

    @classmethod
    def tearDownClass(cls):
        # Destroy the full window (QWebEngine, timers, workers) while the
        # QApplication is alive; leaving it to interpreter shutdown crashed
        # the test process with 0xC0000005 after all tests had passed.
        from PySide6.QtCore import QCoreApplication, QEvent

        window = cls.window
        cls.window = None
        window.hide()
        window.deleteLater()
        for _ in range(5):
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            cls.app.processEvents()
        cls.env.stop()
        cls.tmp.cleanup()

    def _pump(self, condition, timeout=5.0):
        deadline = time.monotonic() + timeout
        while not condition() and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.01)

    def test_transcript_is_inserted_in_the_gui_thread(self):
        window = self.window
        gui = threading.get_ident()
        seen = {}
        original = window.composer.insert_transcript

        def insert(text):
            seen["gui_thread"] = threading.get_ident() == gui
            original(text)

        window.composer.message_input.clear()
        with patch.object(window.composer, "insert_transcript", side_effect=insert), \
                patch("features.voice.controller.VoiceDictationWorker", _FakeWorker):
            window.toggle_voice_from_composer()
            self._pump(lambda: "gui_thread" in seen)
            self._pump(lambda: getattr(window, "_dictation_thread", None) is None)
        self.assertEqual(seen.get("gui_thread"), True, "transcript applied outside the GUI thread")
        self.assertIn("привет джарвис", window.composer.message_input.toPlainText())
        self.assertIsNone(window._dictation_thread, "finished handler did not run")
        self.assertFalse(window.composer._voice_recording)

    def test_composer_follows_accent_change(self):
        composer = self.window.composer
        composer.set_accent_color("#ff3366")
        self.assertIn("#ff3366", composer.styleSheet())
        self.assertEqual(composer.voice_visualizer.accent.name(), "#ff3366")
        self.assertEqual(composer._voice_glow.color().name(), "#ff3366")

    def test_accent_palette_change_reaches_composer(self):
        self.window._set_accent_palette("#33cc66")
        self.assertIn("#33cc66", self.window.composer.styleSheet())


if __name__ == "__main__":
    unittest.main()
