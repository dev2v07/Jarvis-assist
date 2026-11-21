"""JAR-APP-ICON-TRAY-01: tray icon, hide-to-tray and single-instance activation."""

from __future__ import annotations

import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PySide6.QtCore import QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QSystemTrayIcon, QWidget

from frontend.instance_activation import request_existing_instance_activation
from frontend.jarvis_ui import JarvisUI
from frontend.tray_manager import TrayManager


FRONTEND = Path(__file__).resolve().parents[1]
SOURCE = (FRONTEND / "jarvis_ui.py").read_text(encoding="utf-8")
HUD_SOURCE = (FRONTEND / "jarvis_hud.py").read_text(encoding="utf-8")
ICON = FRONTEND / "assets" / "jarvis.ico"


class _FakeTrayIcon:
    class ActivationReason:
        DoubleClick = 2

    instances = []

    def __init__(self, icon, parent):
        self.icon = icon
        self.parent = parent
        self.context_menu = None
        self.visible = False
        self.activated = SimpleNamespace(connect=self._connect, callback=None)
        _FakeTrayIcon.instances.append(self)

    @staticmethod
    def isSystemTrayAvailable():
        return True

    def setToolTip(self, text):
        self.tooltip = text

    def setContextMenu(self, menu):
        self.context_menu = menu

    def show(self):
        self.visible = True

    def hide(self):
        self.visible = False

    def deleteLater(self):
        self.deleted = True

    def _connect(self, callback):
        self.activated.callback = callback


class _Window(QWidget):
    def __init__(self):
        super().__init__()
        self.raised = 0
        self.activated = 0
        self.normal = 0

    def raise_(self):
        self.raised += 1

    def activateWindow(self):
        self.activated += 1

    def showNormal(self):
        self.normal += 1
        super().showNormal()


class _CloseProbe(QWidget):
    closeEvent = JarvisUI.closeEvent

    def __init__(self, available=True):
        super().__init__()
        self._force_exit = False
        self._tray_manager = SimpleNamespace(available=available)
        self.shutdown_calls = 0

    def _shutdown_application(self, event):
        self.shutdown_calls += 1
        event.accept()


class TrayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        _FakeTrayIcon.instances.clear()

    def tearDown(self):
        for manager in getattr(self, "_managers", []):
            manager.shutdown()
        self._managers = []

    def _manager(self, window=None, server_name=None):
        manager = TrayManager(
            window or _Window(),
            ICON,
            self.app,
            server_name=server_name or f"JarvisTrayTest-{uuid.uuid4().hex}",
        )
        self._managers = getattr(self, "_managers", []) + [manager]
        return manager

    def test_icon_and_tray_menu_are_created(self):
        with patch("frontend.tray_manager.QSystemTrayIcon", _FakeTrayIcon):
            manager = self._manager()
        self.assertTrue(manager.available)
        self.assertIsNotNone(manager.tray_icon)
        self.assertFalse(QIcon(str(ICON)).isNull())
        labels = [action.text() for action in manager.menu.actions()]
        self.assertEqual(labels, ["Открыть Jarvis", "Скрыть Jarvis", "", "Выход"])
        self.assertTrue(manager.tray_icon.visible)
        self.assertEqual(manager.tray_icon.tooltip, "Jarvis Assistant")

    def test_ico_contains_required_resolutions(self):
        from PIL import Image

        with Image.open(ICON) as image:
            sizes = set(image.ico.sizes())
        self.assertTrue(
            {(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)}
            .issubset(sizes)
        )

    def test_show_hide_and_double_click_use_same_window(self):
        window = _Window()
        with patch("frontend.tray_manager.QSystemTrayIcon", _FakeTrayIcon):
            manager = self._manager(window)
        window.hide()
        manager.show_window()
        self.assertTrue(window.isVisible())
        self.assertGreaterEqual(window.raised, 1)
        self.assertGreaterEqual(window.activated, 1)

        manager.hide_window()
        self.assertFalse(window.isVisible())
        manager._on_activated(QSystemTrayIcon.ActivationReason.DoubleClick)
        self.assertTrue(window.isVisible())

    def test_menu_exit_emits_only_exit_signal(self):
        with patch("frontend.tray_manager.QSystemTrayIcon", _FakeTrayIcon):
            manager = self._manager()
        exits = []
        manager.exit_requested.connect(lambda: exits.append(True))
        manager.exit_action.trigger()
        self.assertEqual(exits, [True])

    def test_shutdown_removes_tray_and_activation_server(self):
        with patch("frontend.tray_manager.QSystemTrayIcon", _FakeTrayIcon):
            manager = self._manager()
        icon = manager.tray_icon
        manager.shutdown()
        self.assertTrue(icon.deleted)
        self.assertIsNone(manager.tray_icon)
        self.assertIsNone(manager.activation_server)

    def test_close_hides_without_shutdown_when_tray_available(self):
        probe = _CloseProbe(available=True)
        probe.show()
        probe.close()
        self.assertTrue(probe.isHidden())
        self.assertEqual(probe.shutdown_calls, 0)

    def test_explicit_exit_bypasses_hide(self):
        probe = _CloseProbe(available=True)
        probe._force_exit = True
        probe.close()
        self.assertEqual(probe.shutdown_calls, 1)

    def test_no_tray_falls_back_to_full_shutdown(self):
        probe = _CloseProbe(available=False)
        probe.close()
        self.assertEqual(probe.shutdown_calls, 1)

    def test_second_instance_activation_restores_window(self):
        window = _Window()
        server_name = f"JarvisTrayTest-{uuid.uuid4().hex}"
        with patch("frontend.tray_manager.QSystemTrayIcon", _FakeTrayIcon):
            manager = self._manager(window, server_name=server_name)
        window.hide()
        self.assertTrue(
            request_existing_instance_activation(timeout_ms=1000, server_name=server_name)
        )
        for _ in range(20):
            self.app.processEvents()
        self.assertTrue(window.isVisible())
        self.assertIs(manager.window, window)

    def test_main_sets_tray_lifecycle_and_application_icon(self):
        self.assertIn("setQuitOnLastWindowClosed(False)", SOURCE)
        self.assertIn("app.setWindowIcon(QIcon(icon_path))", SOURCE)
        self.assertIn("TrayManager(window, icon_path, app)", SOURCE)
        self.assertIn("window.attach_tray(tray_manager)", SOURCE)

    def test_show_event_restores_desk_only_outside_game_mode(self):
        self.assertEqual(SOURCE.count("    def showEvent(self, event):"), 1)
        show_block = SOURCE.split("    def showEvent(self, event):", 1)[1].split(
            "    def closeEvent(self, event):", 1
        )[0]
        self.assertIn('if not getattr(self, "_game_mode_active", False):', show_block)
        self.assertIn("self._apply_visual_mode(False)", show_block)

    def test_scale_labels_are_normal_and_calibration_overlay_is_separate(self):
        paint = HUD_SOURCE.split("        self.draw_datetime(painter)", 1)[1].split(
            "        # индикаторы", 1
        )[0]
        self.assertIn("if not self.calibration_mode:", paint)
        self.assertIn("self.draw_scale_labels(painter)", paint)
        scale = HUD_SOURCE.split("    def draw_scale_labels", 1)[1].split(
            "    def draw_cpu_load_indicator", 1
        )[0]
        self.assertIn('for label in ("0", "50", "100")', scale)
        self.assertIn("self.scale_label_settings", scale)
        self.assertIn("font.setPixelSize", scale)
        calibration = HUD_SOURCE.split("    def draw_cpu_load_indicator", 1)[1].split(
            "    def draw_scale_labels", 1
        )[0]
        self.assertNotIn("for label, anchor in self.calibration_anchors.items()", calibration)


if __name__ == "__main__":
    unittest.main()
