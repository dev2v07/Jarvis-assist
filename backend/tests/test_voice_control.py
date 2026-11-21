from __future__ import annotations

from unittest.mock import MagicMock, patch

import unittest

from services.app_control_service import ApplicationControlService
from services.telegram_service import TELEGRAM
from services.text_input_service import TextInputService
from services.voice_runtime import VoiceRuntime
from services.window_control_service import (
    PROCESS_ALIASES,
    WINDOW_CONTROL,
    WindowActionResult,
    WindowControlService,
    WindowInfo,
)


def window(title="Telegram", pid=100, process="telegram.exe", hwnd=10, active=False):
    return WindowInfo(hwnd, title, pid, process, True, False, (0, 0, 800, 600), active)


class WindowControlTests(unittest.TestCase):
    def test_activate_verifies_foreground(self):
        service = WindowControlService()
        with patch("services.window_control_service.win32gui") as gui:
            gui.GetForegroundWindow.return_value = 10
            result = service.activate(window(active=False))
        self.assertEqual(result.status, "SUCCESS")

    def test_activate_denied_is_partial(self):
        service = WindowControlService()
        with patch("services.window_control_service.win32gui") as gui:
            gui.GetForegroundWindow.return_value = 99
            result = service.activate(window())
        self.assertEqual(result.status, "PARTIAL")

    def test_close_reports_success_only_after_window_disappears(self):
        service = WindowControlService()
        with patch("services.window_control_service.win32gui") as gui, patch(
            "services.window_control_service.psutil.Process"
        ) as process:
            gui.IsWindow.return_value = False
            gui.IsWindowVisible.return_value = False
            process.return_value.is_running.return_value = False
            result = service.close_window(window(), timeout=0.1)
        self.assertEqual(result.status, "SUCCESS")

    def test_close_still_visible_is_failed(self):
        service = WindowControlService()
        with patch("services.window_control_service.win32gui") as gui:
            gui.PostMessage.return_value = True
            gui.IsWindow.return_value = True
            gui.IsWindowVisible.return_value = True
            result = service.close_window(window(), timeout=0.1)
        self.assertEqual(result.status, "FAILED")

    def test_close_window_but_process_remains_is_partial(self):
        service = WindowControlService()
        with patch("services.window_control_service.win32gui") as gui, patch(
            "services.window_control_service.psutil.Process"
        ) as process:
            gui.IsWindow.return_value = False
            gui.IsWindowVisible.return_value = False
            process.return_value.is_running.return_value = True
            result = service.close_window(window(), timeout=0.1)
        self.assertEqual(result.status, "PARTIAL")


class ApplicationControlTests(unittest.TestCase):
    def test_existing_window_is_activated_and_result_is_truthful(self):
        window_info = window()
        applications = MagicMock()
        windows = MagicMock()
        windows.find_for_query.return_value = [window_info]
        windows.activate.return_value = WindowActionResult("SUCCESS", "active", window_info)
        service = ApplicationControlService(applications, windows)
        result = service.open("telegram")
        self.assertEqual(result.status, "SUCCESS")
        applications.launch.assert_not_called()

    def test_launch_without_window_is_not_reported_as_success(self):
        applications = MagicMock()
        applications.launch.return_value = {"key": "telegram", "name": "Telegram", "target": "Telegram.exe"}
        windows = MagicMock()
        windows.find_for_query.return_value = []
        windows.wait_for_window.return_value = None
        service = ApplicationControlService(applications, windows)
        result = service.open("telegram", timeout=0.05)
        self.assertEqual(result.status, "PARTIAL")
        self.assertIn("окно не появилось", result.message)

    def test_missing_application_is_failed(self):
        applications = MagicMock()
        applications.launch.side_effect = FileNotFoundError
        windows = MagicMock()
        windows.find_for_query.return_value = []
        service = ApplicationControlService(applications, windows)
        result = service.open("missing-app")
        self.assertEqual(result.status, "FAILED")


class TextInputTests(unittest.TestCase):
    def setUp(self):
        self.input = TextInputService()
        self.target = window(title="Telegram", process="telegram.exe")

    def test_insert_uses_clipboard_without_enter_and_restores(self):
        events = []
        class Clipboard:
            value = "previous"
            @classmethod
            def paste(cls): return cls.value
            @classmethod
            def copy(cls, value): events.append(("copy", value)); cls.value = value
        class Keyboard:
            @staticmethod
            def hotkey(*keys): events.append(("hotkey", keys))
        with patch("services.text_input_service.WINDOW_CONTROL.active_window", return_value=self.target), patch(
            "services.text_input_service.pyperclip", Clipboard
        ), patch("services.text_input_service.pyautogui", Keyboard), patch.object(
            self.input, "_read_focused_text", side_effect=["", "Привет, Том!"]
        ):
            result = self.input.insert("Привет, Том!")
        self.assertEqual(result.status, "SUCCESS")
        self.assertIn(("copy", "Привет, Том!"), events)
        self.assertIn(("hotkey", ("ctrl", "v")), events)
        self.assertNotIn(("hotkey", ("enter",)), events)
        self.assertEqual(events[-1], ("copy", "previous"))

    def test_no_active_target_fails_without_paste(self):
        with patch("services.text_input_service.WINDOW_CONTROL.active_window", return_value=None):
            result = self.input.insert("hello")
        self.assertEqual(result.status, "FAILED")
        self.assertIn("Нет активного", result.message)

    def test_unverifiable_field_is_partial_not_success(self):
        class Clipboard:
            value = ""
            @classmethod
            def paste(cls): return cls.value
            @classmethod
            def copy(cls, value): cls.value = value
        class Keyboard:
            @staticmethod
            def hotkey(*keys): pass
        with patch("services.text_input_service.WINDOW_CONTROL.active_window", return_value=self.target), patch(
            "services.text_input_service.pyperclip", Clipboard
        ), patch("services.text_input_service.pyautogui", Keyboard), patch.object(
            self.input, "_read_focused_text", return_value=None
        ):
            result = self.input.insert("hello")
        self.assertEqual(result.status, "PARTIAL")
        self.assertIn("не предоставляет проверку", result.message)


class TelegramTests(unittest.TestCase):
    def test_search_is_opened_but_contact_is_not_auto_selected(self):
        events = []
        opened = WindowActionResult("SUCCESS", "open", window())
        class Keyboard:
            @staticmethod
            def hotkey(*keys): events.append(("hotkey", keys))
        class Clipboard:
            value = "old"
            @classmethod
            def paste(cls): return cls.value
            @classmethod
            def copy(cls, value): events.append(("copy", value)); cls.value = value
        with patch("services.telegram_service.APP_CONTROL.open", return_value=opened), patch(
            "services.telegram_service.WINDOW_CONTROL.activate", return_value=opened
        ), patch("services.telegram_service.WINDOW_CONTROL.active_window", return_value=window()), patch(
            "services.telegram_service.pyautogui", Keyboard
        ), patch("services.telegram_service.pyperclip", Clipboard), patch(
            "services.telegram_service.time.sleep", return_value=None
        ):
            result = TELEGRAM.open_chat("Том")
        self.assertEqual(result.status, "NEEDS_CONFIRMATION")
        self.assertNotIn(("hotkey", ("enter",)), events)
        self.assertIn(("hotkey", ("ctrl", "v")), events)


class WakeAndDictationTests(unittest.TestCase):
    def runtime(self):
        runtime = object.__new__(VoiceRuntime)
        runtime._voice_sessions = None
        runtime._follow_up_until = 0.0
        runtime._mode = "ACTIVE"
        runtime._dictation_state = "IDLE"
        runtime._last_transcript = ""
        runtime._last_response = ""
        runtime._phase = ""
        runtime._spoken = []
        runtime._speak_feedback = lambda text: runtime._spoken.append(text)
        return runtime

    def test_wake_variants_are_prefix_only(self):
        runtime = self.runtime()
        self.assertEqual(runtime._extract_command("дары рысь открой телеграм"), "открой телеграм")
        self.assertEqual(runtime._extract_command("джарвес открой проводник"), "открой проводник")
        self.assertIsNone(runtime._extract_command("пожалуйста дары рысь открой телеграм"))
        self.assertEqual(runtime._extract_command("открой телеграм"), None)

    def test_dictation_starts_inserts_and_stops_without_planner(self):
        runtime = self.runtime()
        target = window(title="Telegram")
        fake = MagicMock()
        fake.active_target.return_value = target
        fake.insert.return_value = MagicMock(status="SUCCESS", message="Текст вставлен.")
        with patch("services.text_input_service.TEXT_INPUT", fake):
            self.assertTrue(runtime._handle_dictation("включи диктовку"))
            self.assertEqual(runtime._dictation_state, "ACTIVE")
            self.assertTrue(runtime._handle_dictation("Привет, Том!"))
            fake.insert.assert_called_once_with("Привет, Том!")
            self.assertTrue(runtime._handle_dictation("закончи диктовку"))
            self.assertEqual(runtime._dictation_state, "IDLE")

    def test_dictation_without_target_does_not_enter_mode(self):
        runtime = self.runtime()
        fake = MagicMock()
        fake.active_target.return_value = None
        with patch("services.text_input_service.TEXT_INPUT", fake):
            self.assertTrue(runtime._handle_dictation("включи диктовку"))
        self.assertEqual(runtime._dictation_state, "IDLE")

    def test_telegram_contact_handler_does_not_send(self):
        runtime = self.runtime()
        result = WindowActionResult("NEEDS_CONFIRMATION", "Поиск открыт.", window())
        with patch("services.telegram_service.TELEGRAM.open_chat", return_value=result) as open_chat:
            self.assertTrue(runtime._handle_telegram_contact("открой чат с Томом"))
        open_chat.assert_called_once_with("томом")
        self.assertIn("Поиск открыт", runtime._spoken[-1])


if __name__ == "__main__":
    unittest.main()
