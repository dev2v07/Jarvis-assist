"""Phase 3.1 behavioral contracts: polling, state reconciliation, workers."""

from __future__ import annotations

import unittest

from frontend.jarvis_ui import JarvisUI


class _Page:
    def __init__(self, scripts):
        self.scripts = scripts

    def runJavaScript(self, script):
        self.scripts.append(str(script))


class _PageHost:
    def __init__(self):
        self.scripts = []

    def page(self):
        return _Page(self.scripts)


class _Composer:
    def __init__(self):
        self.active = None
        self.status = None
        self._voice_chat_active = False

    def set_voice_chat_active(self, active, status=""):
        self.active = bool(active)
        self.status = status
        self._voice_chat_active = bool(active)


class _FakeThread:
    def isRunning(self):
        return False


class _ChatHistoryProbe:
    _apply_chat_history = JarvisUI._apply_chat_history

    def __init__(self):
        self.chat_view = _PageHost()
        self.current_chat_id = "chat-1"
        self._chat_history_generation = 1

    def _chat_history_failed(self, *_args):
        raise AssertionError("valid history must not fail")


class _NavProbe:
    on_menu_row_changed = JarvisUI.on_menu_row_changed

    def __init__(self):
        self.chat_view = _PageHost()
        self.pages = self
        self.current_index = None
        self.headers = []
        self.stopped = []

    def currentIndex(self):
        return self.current_index

    def setCurrentIndex(self, index):
        self.current_index = index

    def _stop_voice_mode_for_navigation(self, reason, force=False, include_runtime=False):
        self.stopped.append((reason, force, include_runtime))

    def set_settings_header_visible(self, visible):
        self.headers.append(visible)


class _VoiceProbe:
    _stop_voice_chat_before_switch = JarvisUI._stop_voice_chat_before_switch
    _apply_voice_ui_state = JarvisUI._apply_voice_ui_state
    _dictation_finished = JarvisUI._dictation_finished
    _track_voice_turn_activity = JarvisUI._track_voice_turn_activity

    def __init__(self):
        self.current_chat_id = "chat-a"
        self.jarvis_state = True
        self._voice_chat_id = "chat-a"
        self.composer = _Composer()
        self._dictation_worker = object()
        self._dictation_thread = _FakeThread()
        self._dictation_generation = 2
        self.calls = []
        self.assistant_state = None
        self.assistant_message = None
        self._last_voice_activity_turn = ""
        self.activity = []

    def _stop_voice_mode_for_navigation(self, reason, force=False, include_runtime=False):
        self.calls.append((reason, force, include_runtime))

    def _set_assistant_ui(self, enabled, message=None):
        self.jarvis_state = bool(enabled)
        self.assistant_state = bool(enabled)
        self.assistant_message = message

    def _mark_chat_activity(self, chat_id, *, unread=False):
        self.activity.append((chat_id, unread))


class _StopProbe:
    _stop_voice_mode_for_navigation = JarvisUI._stop_voice_mode_for_navigation
    _apply_voice_ui_state = JarvisUI._apply_voice_ui_state

    def __init__(self):
        self.jarvis_state = True
        self._voice_chat_id = "chat-a"
        self._voice_chat_toggle_pending = False
        self.composer = _Composer()
        self.voice_mode_overlay = None
        self.assistant_label = type(
            "Label", (), {"text": "", "setText": lambda self, value: setattr(self, "text", value)}
        )()
        self.operations = []

    def _set_assistant_ui(self, enabled, message=None):
        self.jarvis_state = bool(enabled)

    def _run_network_operation(self, operation, success, error_callback, **kwargs):
        self.operations.append((operation, success, error_callback, kwargs))


class Phase31FrontendContractTests(unittest.TestCase):
    def test_existing_chat_starts_polling_after_history_apply(self) -> None:
        probe = _ChatHistoryProbe()
        probe._apply_chat_history({"messages": []}, "chat-1", 1)
        self.assertTrue(
            any("window.startPolling" in script and '"chat-1"' in script
                for script in probe.chat_view.scripts)
        )

    def test_leaving_chat_section_stops_polling(self) -> None:
        probe = _NavProbe()
        probe.on_menu_row_changed(0)
        self.assertTrue(any("window.stopPolling" in script for script in probe.chat_view.scripts))

    def test_new_chat_row_does_not_stop_polling_it_just_started(self) -> None:
        probe = _NavProbe()
        probe.create_new_chat = lambda: probe.stopped.append(("created", False, False))
        probe.on_menu_row_changed(1)
        self.assertFalse(any("window.stopPolling" in script for script in probe.chat_view.scripts))

    def test_runtime_active_chat_switch_stops_voice_session(self) -> None:
        probe = _VoiceProbe()
        probe._stop_voice_chat_before_switch("chat-b")
        self.assertEqual(len(probe.calls), 1)
        self.assertEqual(probe.calls[0][0], "смене диалога")
        self.assertTrue(probe.calls[0][2])

    def test_stop_for_navigation_closes_runtime_state_after_backend_ack(self) -> None:
        probe = _StopProbe()
        probe._stop_voice_mode_for_navigation("смене диалога", include_runtime=True)
        self.assertEqual(probe.operations[0][0], "voice-session-stop")
        self.assertFalse(probe.composer.active)
        success = probe.operations[0][1]
        success({"ok": True})
        self.assertFalse(probe.jarvis_state)
        self.assertEqual(probe._voice_chat_id, "")
        self.assertFalse(probe._voice_chat_toggle_pending)

    def test_voice_ui_state_reconciles_sidebar_composer_and_chat(self) -> None:
        probe = _VoiceProbe()
        probe._apply_voice_ui_state(True, "chat-x", "active")
        self.assertTrue(probe.jarvis_state)
        self.assertEqual(probe._voice_chat_id, "chat-x")
        self.assertTrue(probe.composer.active)
        self.assertEqual(probe.composer.status, "active")

        probe._apply_voice_ui_state(False, "chat-x", "stopped")
        self.assertFalse(probe.jarvis_state)
        self.assertEqual(probe._voice_chat_id, "")
        self.assertFalse(probe.composer.active)

    def test_stale_dictation_finished_does_not_clear_new_worker(self) -> None:
        probe = _VoiceProbe()
        worker, thread = probe._dictation_worker, probe._dictation_thread
        probe._dictation_finished(1)
        self.assertIs(probe._dictation_worker, worker)
        self.assertIs(probe._dictation_thread, thread)
        probe._dictation_finished(2)
        self.assertIsNone(probe._dictation_worker)
        self.assertIsNone(probe._dictation_thread)

    def test_voice_activity_updates_recents_once_per_turn(self) -> None:
        probe = _VoiceProbe()
        data = {
            "last_transcript": "привет",
            "last_response": "ответ",
            "last_turn_metrics": {"turn_id": "turn-1", "chat_id": "chat-a"},
            "voice_session": {"chat_id": "chat-a"},
        }
        probe._track_voice_turn_activity(data)
        probe._track_voice_turn_activity(data)
        self.assertEqual(probe.activity, [("chat-a", False)])

    def test_voice_activity_marks_noncurrent_chat_unread(self) -> None:
        probe = _VoiceProbe()
        probe.current_chat_id = "chat-other"
        probe._track_voice_turn_activity(
            {
                "last_transcript": "привет",
                "last_turn_metrics": {"turn_id": "turn-2", "chat_id": "chat-a"},
            }
        )
        self.assertEqual(probe.activity, [("chat-a", True)])


if __name__ == "__main__":
    unittest.main()
