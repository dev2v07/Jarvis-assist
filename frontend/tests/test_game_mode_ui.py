"""GAME 1.0 UI, mode switching and session-context tests."""

from __future__ import annotations

import unittest
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QComboBox, QLabel, QPlainTextEdit, QPushButton, QWidget

from frontend.jarvis_ui import GameCoachWindow, JarvisUI

FRONTEND_DIR = Path(__file__).resolve().parents[1]
SOURCE = (
    (FRONTEND_DIR / "jarvis_ui.py").read_text(encoding="utf-8")
    + "\n"
    + (FRONTEND_DIR / "features" / "game" / "controller.py").read_text(encoding="utf-8")
    + "\n"
    + (FRONTEND_DIR / "features" / "chat" / "sessions.py").read_text(encoding="utf-8")
)


class _Settings:
    def __init__(self, data=None):
        self.data = dict(data or {})

    def value(self, key, default=None):
        return self.data.get(key, default)

    def setValue(self, key, value):
        self.data[key] = value

    def remove(self, key):
        self.data.pop(key, None)

    def sync(self):
        pass


class _Pages:
    def __init__(self):
        self.index = 0

    def currentIndex(self):
        return self.index

    def setCurrentIndex(self, index):
        self.index = index


class _Animation:
    def __init__(self):
        self.rotator_visible = True
        self.rotator_enabled = True


class _Hud:
    def __init__(self):
        self.animation = _Animation()


class _FakeGameWindow:
    def __init__(self):
        self.visible = False
        self._restore_maximized = False

    def show(self):
        self.visible = True

    def hide(self):
        self.visible = False

    def isVisible(self):
        return self.visible

    def isMinimized(self):
        return False

    def isMaximized(self):
        return False

    def saveGeometry(self):
        return b""

    def raise_(self):
        pass

    def activateWindow(self):
        pass


class _GameVisualProbe(QWidget):
    _apply_visual_mode = JarvisUI._apply_visual_mode
    _set_game_status = JarvisUI._set_game_status
    toggle_game_mode = JarvisUI.toggle_game_mode
    enter_game_mode = JarvisUI.enter_game_mode
    exit_game_mode = JarvisUI.exit_game_mode
    _deactivate_game_mode_from_window = JarvisUI._deactivate_game_mode_from_window

    def __init__(self):
        super().__init__()
        self.hud = _Hud()
        self._game_mode_active = False
        self.game_window = None
        self._game_name = "Dota 2"
        self.game_selector = QComboBox()
        self.game_selector.setEditable(True)
        self.game_selector.addItems(["Dota 2", "CS2"])
        self.game_status_label = QLabel()
        self.assistant_label = QLabel()
        self._ensure_game_session = lambda: None
        self._saved = 0

    def _create_game_window(self):
        if self.game_window is None:
            self.game_window = _FakeGameWindow()
        return self.game_window

    def _restore_game_window_geometry(self):
        pass

    def _save_game_window_geometry(self):
        self._saved += 1


class _GamePageProbe(QWidget):
    _build_game_page = JarvisUI._build_game_page
    _game_library = JarvisUI._game_library
    _game_render_welcome = JarvisUI._game_render_welcome
    _game_surface_stylesheet = JarvisUI._game_surface_stylesheet
    _apply_game_accent = JarvisUI._apply_game_accent
    GAME_PRESETS = JarvisUI.GAME_PRESETS

    def __init__(self):
        super().__init__()
        self._game_name = "Dota 2"

    def exit_game_mode(self):
        pass

    def _game_quick_action(self, kind):
        pass

    def _send_game_message(self, text=None):
        pass

    def _on_game_changed(self, text):
        pass


class _GameSessionProbe(QWidget):
    _create_game_session = JarvisUI._create_game_session
    _remember_game_for_session = JarvisUI._remember_game_for_session
    _game_session_games = JarvisUI._game_session_games

    def __init__(self):
        super().__init__()
        self._game_chat_id = ""
        self._game_name = "Elden Ring"
        self._game_pending_message = ""
        self._game_session_ready = False
        self.ui_settings = _Settings()
        self.requests = []
        self.welcome = 0
        self.statuses = []
        self.sent_pending = ""

    def _run_network_operation(self, operation, callback, error_callback, **kwargs):
        self.requests.append((operation, callback, error_callback, kwargs))

    def _game_render_welcome(self):
        self.welcome += 1

    def _set_game_status(self, text, error=False):
        self.statuses.append(text)

    def _game_failure(self, message):
        self.statuses.append(message)

    def _send_game_message(self, text):
        self.sent_pending = text


class _GameSendProbe(QWidget):
    _send_game_message = JarvisUI._send_game_message

    def __init__(self):
        super().__init__()
        self._game_chat_id = "game-1"
        self._game_name = "Counter-Strike 2"
        self._game_request_in_flight = False
        self._game_pending_message = ""
        self.ui_settings = _Settings({
            "custom_instructions": "Будь краток.",
            "preferred_address": "сэр",
            "chat_system_prompt": "Отвечай по делу.",
        })
        self.requests = []
        self.messages = []
        self.statuses = []
        self.game_input = QPlainTextEdit()
        self.game_send_button = QPushButton()

    def _run_network_operation(self, operation, callback, error_callback, **kwargs):
        self.requests.append((operation, callback, error_callback, kwargs))

    def _append_game_message(self, role, content, error=False):
        self.messages.append((role, content, error))

    def _set_game_status(self, text, error=False):
        self.statuses.append(text)

    def _game_failure(self, message):
        self.messages.append(("assistant", message, True))
        self.statuses.append(message)


class GameModeVisualTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_enter_and_exit_sync_functional_and_visual_modes(self):
        probe = _GameVisualProbe()
        probe._apply_visual_mode(False)
        self.assertFalse(probe.hud.animation.rotator_visible)
        self.assertFalse(probe._game_mode_active)

        message = probe.toggle_game_mode()

        self.assertEqual(message, "GAME MODE")
        self.assertTrue(probe._game_mode_active)
        self.assertTrue(probe.game_window.isVisible())
        self.assertTrue(probe.hud.animation.rotator_visible)
        self.assertTrue(probe.hud.animation.rotator_enabled)
        self.assertIn("Dota 2", probe.game_status_label.text())

        message = probe.toggle_game_mode()

        self.assertEqual(message, "DESK MODE")
        self.assertFalse(probe._game_mode_active)
        self.assertFalse(probe.game_window.isVisible())
        self.assertFalse(probe.hud.animation.rotator_visible)
        self.assertFalse(probe.hud.animation.rotator_enabled)
        self.assertGreaterEqual(probe._saved, 1)

    def test_window_close_deactivates_game_mode(self):
        probe = _GameVisualProbe()
        probe.enter_game_mode()
        probe._deactivate_game_mode_from_window()

        self.assertFalse(probe._game_mode_active)
        self.assertFalse(probe.hud.animation.rotator_visible)

    def test_repeated_toggles_are_stable_and_do_not_duplicate_windows(self):
        probe = _GameVisualProbe()
        for _index in range(3):
            probe.toggle_game_mode()
            self.assertTrue(probe.game_window.isVisible())
            self.assertTrue(probe.hud.animation.rotator_visible)
            window = probe.game_window
            probe.toggle_game_mode()
            self.assertFalse(probe.game_window.isVisible())
            self.assertFalse(probe.hud.animation.rotator_visible)
            self.assertIs(probe.game_window, window)

    def test_game_uses_the_existing_animation_adapter(self):
        self.assertIn("rotator_visible = bool(game_mode)", SOURCE)
        self.assertIn("rotator_enabled = bool(game_mode)", SOURCE)
        self.assertNotIn("hud.animation.toggle_game_mode()", SOURCE)
        self.assertIn("message = self.toggle_game_mode()", SOURCE)


class _GameSessionCheckProbe(QWidget):
    _ensure_game_session = JarvisUI._ensure_game_session

    def __init__(self):
        super().__init__()
        self._game_chat_id = "saved-game"
        self._game_history_generation = 0
        self._game_session_ready = True
        self.ui_settings = _Settings({"game_chat_id": "saved-game"})
        self.requests = []
        self.created = 0
        self.loaded = []
        self.failures = []

    def _run_network_operation(self, operation, callback, error_callback, **kwargs):
        self.requests.append((operation, callback, error_callback, kwargs))

    def _create_game_session(self):
        self.created += 1

    def _load_game_history(self, chat_id, **kwargs):
        self.loaded.append((chat_id, kwargs))

    def _game_failure(self, message):
        self.failures.append(message)


class _GameWindowOwner(_GamePageProbe):
    def __init__(self):
        super().__init__()
        self.deactivated = 0
        self.saved = 0

    def _save_game_window_geometry(self):
        self.saved += 1

    def _deactivate_game_mode_from_window(self):
        self.deactivated += 1


class GameWorkspaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_game_page_builds_real_controls(self):
        probe = _GamePageProbe()
        probe.accent_hex = "#ff00aa"
        self.assertIsInstance(probe._game_library(), list)
        page = probe._build_game_page()

        self.assertIsNotNone(page)
        self.assertGreaterEqual(probe.game_selector.count(), 1)
        self.assertTrue(probe.game_selector.isEditable())
        self.assertIsNotNone(probe.game_chat_view)
        self.assertIsNotNone(probe.game_input)
        labels = {button.text() for button in page.findChildren(QPushButton)}
        self.assertIn("СОВЕТЫ", labels)
        self.assertIn("ТАКТИКА", labels)
        self.assertIn("ПРОХОЖДЕНИЕ", labels)
        self.assertIn("АНАЛИЗ СИТУАЦИИ", labels)
        self.assertNotIn("ОБЩЕНИЕ", labels)
        self.assertIn("↑", labels)
        self.assertIn("#ff00aa", probe.game_send_button.styleSheet().lower())
        self.assertIn("ff00aa", probe.game_panel.styleSheet().lower())

        probe.accent_hex = "#00ff77"
        probe._apply_game_accent()

        self.assertIn("#00ff77", probe.game_send_button.styleSheet().lower())
        self.assertIn("00ff77", probe.game_panel.styleSheet().lower())

    def test_game_window_is_independent_and_closable(self):
        owner = _GameWindowOwner()
        window = GameCoachWindow(owner)

        self.assertTrue(window.windowFlags() & Qt.WindowType.Window)
        self.assertTrue(window.windowFlags() & Qt.WindowType.FramelessWindowHint)
        self.assertTrue(window.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground))
        self.assertIsNone(window.parent())
        self.assertGreaterEqual(window.minimumWidth(), 300)
        self.assertGreaterEqual(window.minimumHeight(), 440)
        self.assertIsNotNone(window.content)

        window.resize(1000, 700)
        from PySide6.QtCore import QPoint

        self.assertIsNotNone(window._resize_edges(QPoint(2, 2)))
        self.assertIsNotNone(window._resize_edges(QPoint(998, 698)))
        self.assertIsNone(window._resize_edges(QPoint(500, 350)))

        window.close()

        self.assertEqual(owner.deactivated, 1)
        self.assertGreaterEqual(owner.saved, 1)

    def test_game_session_is_created_with_game_mode(self):
        probe = _GameSessionProbe()

        probe._create_game_session()

        operation, _callback, _error, kwargs = probe.requests[0]
        self.assertEqual(operation, "session-create")
        self.assertEqual(kwargs["payload"]["mode"], "GAME")
        self.assertEqual(kwargs["payload"]["title"], "GAME COACH")

        _operation, callback, _error, _kwargs = probe.requests[0]
        callback({"id": "game-1"})
        self.assertEqual(probe._game_chat_id, "game-1")
        self.assertEqual(probe.ui_settings.value("game_chat_id"), "game-1")
        self.assertIn("game-1", probe.ui_settings.value("game_session_games", "{}"))
        self.assertEqual(probe.welcome, 1)

    def test_pending_message_is_sent_after_session_creation(self):
        probe = _GameSessionProbe()
        probe._game_pending_message = "Как играть?"

        probe._create_game_session()
        _operation, callback, _error, _kwargs = probe.requests[0]
        callback({"id": "game-1"})

        self.assertEqual(probe.sent_pending, "Как играть?")

    def test_message_carries_game_and_chat_id(self):
        probe = _GameSendProbe()

        probe._send_game_message("Что делать на старте?")

        operation, callback, _error, kwargs = probe.requests[0]
        self.assertEqual(operation, "chat-send")
        self.assertEqual(kwargs["payload"]["chat_id"], "game-1")
        self.assertEqual(kwargs["payload"]["message"], "Что делать на старте?")
        self.assertIn("Counter-Strike 2", kwargs["payload"]["custom_instructions"])
        self.assertIn("Будь краток", kwargs["payload"]["custom_instructions"])
        self.assertEqual(probe.messages[0][0], "user")

        callback({"response": "Держи линию."})
        self.assertEqual(probe.messages[-1], ("assistant", "Держи линию.", False))
        self.assertFalse(probe._game_request_in_flight)
        self.assertTrue(probe.game_send_button.isEnabled())

    def test_llm_failure_is_shown_without_internal_details(self):
        probe = _GameSendProbe()
        probe._send_game_message("Тактика?")

        _operation, _callback, error_callback, _kwargs = probe.requests[0]
        error_callback("Backend не отвечает")

        self.assertFalse(probe._game_request_in_flight)
        self.assertIn("Не удалось получить ответ", probe.messages[-1][1])
        self.assertIn("Backend не отвечает", probe.messages[-1][1])

    def test_duplicate_send_is_ignored_while_in_flight(self):
        probe = _GameSendProbe()
        probe._send_game_message("Первый")
        probe._send_game_message("Второй")

        self.assertEqual(len(probe.requests), 1)

    def test_existing_game_session_is_reused(self):
        probe = _GameSessionCheckProbe()

        probe._ensure_game_session()
        operation, callback, _error, _kwargs = probe.requests[0]
        self.assertEqual(operation, "sessions")
        callback({"sessions": [{"id": "saved-game", "mode": "GAME"}]})

        self.assertEqual(probe.loaded, [("saved-game", {"create_on_missing": False})])
        self.assertEqual(probe.created, 0)

    def test_deleted_game_session_is_recreated(self):
        probe = _GameSessionCheckProbe()

        probe._ensure_game_session()
        _operation, callback, _error, _kwargs = probe.requests[0]
        callback({"sessions": [{"id": "other", "mode": "GAME"}]})

        self.assertEqual(probe.created, 1)
        self.assertEqual(probe._game_chat_id, "")
        self.assertIsNone(probe.ui_settings.value("game_chat_id"))

    def test_game_sessions_are_hidden_from_normal_lists(self):
        self.assertEqual(SOURCE.count('str(session.get("mode") or "").upper() != "GAME"'), 2)


if __name__ == "__main__":
    unittest.main()
