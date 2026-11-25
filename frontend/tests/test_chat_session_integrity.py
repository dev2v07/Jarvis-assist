"""Regression checks for chat selection, assistant state and chat deletion."""

from __future__ import annotations

import unittest
from pathlib import Path

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QWidget

from frontend.jarvis_ui import JarvisUI
from frontend.toggle_switch import ToggleSwitch

FRONTEND_DIR = Path(__file__).resolve().parents[1]
SOURCE = (
    (FRONTEND_DIR / "jarvis_ui.py").read_text(encoding="utf-8")
    + "\n"
    + (FRONTEND_DIR / "features" / "chat" / "sessions.py").read_text(encoding="utf-8")
    + "\n"
    + (FRONTEND_DIR / "features" / "voice" / "controller.py").read_text(encoding="utf-8")
)


class _Pulse:
    def __init__(self):
        self.started = 0
        self.stopped = 0

    def start(self):
        self.started += 1

    def stop(self):
        self.stopped += 1


class _Glow:
    def __init__(self):
        self.radius = None

    def setBlurRadius(self, value):
        self.radius = value


class _AssistantUiProbe(QWidget):
    _set_assistant_ui = JarvisUI._set_assistant_ui

    def __init__(self):
        super().__init__()
        self.jarvis_state = False
        self._microphone_enabled = True
        self.assistant_toggle = ToggleSwitch()
        self.microphone_toggle = ToggleSwitch()
        self.jarvis_button = QPushButton()
        self.pulse_anim = _Pulse()
        self.glow = _Glow()
        self.assistant_label = QLabel()


class _VoiceProbe(QWidget):
    _toggle_voice_runtime = JarvisUI._toggle_voice_runtime
    _apply_voice_ui_state = JarvisUI._apply_voice_ui_state
    _adopt_voice_chat = JarvisUI._adopt_voice_chat

    def __init__(self):
        super().__init__()
        self._voice_autostart_enabled = True
        self._voice_toggle_pending = False
        self._voice_chat_id = ""
        self.jarvis_state = False
        self._microphone_enabled = True
        self.current_chat_id = "default"
        self.requests = []
        self.assistant_states = []
        self.refreshed = 0

    def _voice_microphone_index(self):
        return 2

    def _run_network_operation(self, operation, success, failure, **kwargs):
        completion = kwargs.pop("on_complete", None)

        def ok(data):
            if completion:
                completion()
            success(data)

        def bad(error):
            if completion:
                completion()
            failure(error)

        self.requests.append((operation, ok, bad, kwargs))

    def _set_assistant_ui(self, enabled, message=None):
        self.jarvis_state = bool(enabled)
        self.assistant_states.append((enabled, message))

    def _refresh_active_chat_visuals(self):
        self.refreshed += 1

    def load_history_sessions(self):
        pass

    def load_chat_history(self):
        pass


class _DeleteProbe(QWidget):
    _request_chat_deletion = JarvisUI._request_chat_deletion
    _delete_chat_now = JarvisUI._delete_chat_now
    _after_chat_deleted = JarvisUI._after_chat_deleted

    def __init__(self):
        super().__init__()
        self._voice_chat_id = ""
        self.jarvis_state = False
        self.current_chat_id = "chat-1"
        self.operations = []
        self.session_ops = []
        self.removed = []
        self.assistant_states = []
        self.refreshed = 0
        self.history_loads = 0
        self.session_loads = 0
        self.js_calls = []
        self.chat_view = self

    # chat_view.page().runJavaScript(...)
    def page(self):
        return self

    def runJavaScript(self, code):
        self.js_calls.append(code)

    def _run_network_operation(self, operation, success, failure, **kwargs):
        self.operations.append((operation, success, failure, kwargs))

    def _run_session_operation(self, operation, chat_id, *, on_success=None, **kwargs):
        self.session_ops.append((operation, chat_id, on_success, kwargs))

    def _remove_chat_item(self, chat_id):
        self.removed.append(chat_id)

    def _refresh_active_chat_visuals(self):
        self.refreshed += 1

    def _set_assistant_ui(self, enabled, message=None):
        self.jarvis_state = bool(enabled)
        self.assistant_states.append((enabled, message))

    def load_chat_history(self):
        self.history_loads += 1

    def load_chat_sessions(self):
        self.session_loads += 1


class AssistantStartChatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_start_uses_the_selected_chat(self):
        probe = _VoiceProbe()
        probe.current_chat_id = "default"

        probe._toggle_voice_runtime()

        operation, _success, _failure, kwargs = probe.requests[-1]
        self.assertEqual(operation, "voice-start")
        self.assertEqual(kwargs["payload"]["source"], "chat")
        self.assertEqual(kwargs["payload"]["chat_id"], "default")

    def test_success_keeps_the_selected_chat(self):
        probe = _VoiceProbe()
        probe.current_chat_id = "default"
        probe._toggle_voice_runtime()
        _operation, success, _failure, _kwargs = probe.requests[-1]

        success({"enabled": True, "voice_session": {"chat_id": "default"}})

        self.assertTrue(probe.jarvis_state)
        self.assertEqual(probe._voice_chat_id, "default")
        self.assertEqual(probe.current_chat_id, "default")
        self.assertEqual(probe.refreshed, 0)

    def test_draft_chat_creates_one_session_and_adopts_it(self):
        probe = _VoiceProbe()
        probe.current_chat_id = "draft_abc"
        probe._toggle_voice_runtime()
        operation, success, _failure, kwargs = probe.requests[-1]

        self.assertEqual(operation, "voice-start")
        self.assertEqual(kwargs["payload"]["source"], "widget")
        self.assertNotIn("chat_id", kwargs["payload"])

        success({"enabled": True, "voice_session": {"chat_id": "created-chat"}})

        self.assertEqual(probe.current_chat_id, "created-chat")
        self.assertEqual(probe._voice_chat_id, "created-chat")
        self.assertEqual(probe.refreshed, 1)

    def test_stop_reports_the_backend_state(self):
        probe = _VoiceProbe()
        probe.jarvis_state = True
        probe._voice_chat_id = "default"

        probe._toggle_voice_runtime()

        operation, success, _failure, kwargs = probe.requests[-1]
        self.assertEqual(operation, "voice-stop")
        self.assertIsNone(kwargs["payload"])

        success({"enabled": False})
        self.assertFalse(probe.jarvis_state)
        self.assertEqual(probe._voice_chat_id, "")

    def test_start_stop_start_stop_sequence(self):
        probe = _VoiceProbe()
        for expected in (True, False, True, False):
            probe._toggle_voice_runtime()
            operation, success, _failure, _kwargs = probe.requests[-1]
            self.assertEqual(operation, "voice-start" if expected else "voice-stop")
            success({"enabled": expected, "voice_session": {"chat_id": "default"}})
            self.assertEqual(probe.jarvis_state, expected)

    def test_failed_start_does_not_report_active(self):
        probe = _VoiceProbe()
        probe.jarvis_state = False
        probe._toggle_voice_runtime()
        _operation, _success, failure, _kwargs = probe.requests[-1]

        failure("backend down")

        self.assertFalse(probe.jarvis_state)
        self.assertEqual(probe._voice_chat_id, "")


class AssistantSwitchVisualTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_stop_moves_the_knob_to_the_off_position(self):
        probe = _AssistantUiProbe()
        probe._set_assistant_ui(True, "on")
        QTest.qWait(260)
        self.assertTrue(probe.assistant_toggle.isChecked())
        self.assertEqual(probe.assistant_toggle.circle_pos, 21)
        self.assertEqual(probe.jarvis_button.text(), "STOP")

        probe._set_assistant_ui(False, "off")
        QTest.qWait(260)
        self.assertFalse(probe.assistant_toggle.isChecked())
        self.assertEqual(probe.assistant_toggle.circle_pos, 3)
        self.assertEqual(probe.jarvis_button.text(), "START")
        self.assertGreaterEqual(probe.pulse_anim.stopped, 1)

    def test_repeated_start_stop_keeps_the_knob_in_sync(self):
        probe = _AssistantUiProbe()
        for _index in range(2):
            probe._set_assistant_ui(True)
            QTest.qWait(220)
            self.assertEqual(probe.assistant_toggle.circle_pos, 21)
            probe._set_assistant_ui(False)
            QTest.qWait(220)
            self.assertEqual(probe.assistant_toggle.circle_pos, 3)

    def test_animation_is_a_noop_when_knob_already_at_target(self):
        toggle = ToggleSwitch()
        toggle.setChecked(True)
        QTest.qWait(240)
        self.assertEqual(toggle.circle_pos, 21)

        toggle.start_animation()
        QTest.qWait(30)

        self.assertEqual(toggle.circle_pos, 21)

    def test_assistant_stop_does_not_move_microphone_knob(self):
        probe = _AssistantUiProbe()
        probe._microphone_enabled = True
        probe._set_assistant_ui(True)
        QTest.qWait(240)
        self.assertTrue(probe.microphone_toggle.isChecked())
        self.assertEqual(probe.microphone_toggle.circle_pos, 21)

        probe._set_assistant_ui(False)
        QTest.qWait(30)

        self.assertTrue(probe.microphone_toggle.isChecked())
        self.assertGreater(probe.microphone_toggle.circle_pos, 15)
        QTest.qWait(240)
        self.assertEqual(probe.microphone_toggle.circle_pos, 21)


class ChatDeletionFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_deleting_voice_bound_chat_stops_voice_first(self):
        probe = _DeleteProbe()
        probe._voice_chat_id = "chat-1"
        probe.jarvis_state = True

        probe._request_chat_deletion("chat-1")

        self.assertEqual([item[0] for item in probe.operations], ["voice-stop"])
        _operation, success, _failure, _kwargs = probe.operations[0]
        success({"enabled": False})
        self.assertEqual([item[0] for item in probe.session_ops], ["session-delete"])
        self.assertFalse(probe.jarvis_state)

    def test_regular_delete_does_not_stop_voice(self):
        probe = _DeleteProbe()
        probe._voice_chat_id = "other-chat"
        probe.jarvis_state = True

        probe._request_chat_deletion("chat-1")

        self.assertEqual(probe.operations, [])
        self.assertEqual([item[0] for item in probe.session_ops], ["session-delete"])

    def test_deleted_current_chat_switches_to_default(self):
        probe = _DeleteProbe()
        probe.current_chat_id = "chat-1"
        probe._request_chat_deletion("chat-1")
        _operation, _chat_id, on_success, _kwargs = probe.session_ops[0]

        on_success({"ok": True})

        self.assertEqual(probe.removed, ["chat-1"])
        self.assertEqual(probe.current_chat_id, "default")
        self.assertEqual(probe.refreshed, 1)
        self.assertEqual(probe.history_loads, 1)
        self.assertEqual(probe.session_loads, 1)
        self.assertTrue(any('setCurrentChatId("default")' in call for call in probe.js_calls))

    def test_deleted_other_chat_keeps_selection(self):
        probe = _DeleteProbe()
        probe.current_chat_id = "chat-2"
        probe._request_chat_deletion("chat-1")
        _operation, _chat_id, on_success, _kwargs = probe.session_ops[0]

        on_success({"ok": True})

        self.assertEqual(probe.removed, ["chat-1"])
        self.assertEqual(probe.current_chat_id, "chat-2")
        self.assertEqual(probe.history_loads, 0)
        self.assertEqual(probe.session_loads, 1)

    def test_stale_chat_id_is_never_used_after_deletion(self):
        probe = _DeleteProbe()
        probe.current_chat_id = "chat-1"
        probe._request_chat_deletion("chat-1")
        _operation, _chat_id, on_success, _kwargs = probe.session_ops[0]
        on_success({"ok": True})

        self.assertNotEqual(probe.current_chat_id, "chat-1")

    def test_contract_keeps_a_single_delete_request(self):
        body = SOURCE.split("def _delete_chat_now(", 1)[1].split("def _after_chat_deleted", 1)[0]
        self.assertEqual(body.count("_run_session_operation("), 1)
        self.assertIn('"session-delete"', body)

    def test_voice_worker_recovery_binds_the_current_chat(self):
        body = SOURCE.split("def _apply_voice_status(", 1)[1].split("def _update_voice_debug", 1)[0]
        self.assertIn('payload["source"] = "chat"', body)
        self.assertIn('payload["chat_id"] = chat_id', body)
        self.assertIn("ensure_worker(payload)", body)
        self.assertNotIn("ensure_worker({", body)

    def test_status_poll_does_not_flip_the_button_during_a_toggle(self):
        body = SOURCE.split("def _apply_voice_status(", 1)[1].split("def _update_voice_debug", 1)[0]
        self.assertIn("and not self._voice_toggle_pending", body)


if __name__ == "__main__":
    unittest.main()
