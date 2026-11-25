"""Settings → «Виджеты»: tiles put widgets on the desktop and remember them."""

from __future__ import annotations

import json
import unittest

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication, QLabel, QWidget

from frontend.features.desktop_widgets import DesktopWidgetManager
from frontend.pages.settings.sections.widgets import DesktopWidgetTile


class _Settings:
    def __init__(self):
        self.data = {}

    def value(self, key, default=None, type=None):
        return self.data.get(key, default)

    def setValue(self, key, value):
        self.data[key] = value


class _Owner(QWidget):
    def __init__(self):
        super().__init__()
        self.widget_settings = {"status_widget_enabled": False}
        self.ui_settings = _Settings()
        self.accent_hex = "#ff8800"
        self.assistant_label = QLabel()
        self.status_widget = QWidget()
        self.detached_weather = None
        self.desktop_widgets = DesktopWidgetManager(self)

    def apply_status_widget_settings(self):
        self.status_widget.setVisible(bool(self.widget_settings["status_widget_enabled"]))

    def close_status_widget(self):
        self.widget_settings["status_widget_enabled"] = False
        self.status_widget.hide()

    def save_status_widget_position(self, widget):
        pass


class DesktopWidgetsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_clock_and_system_widgets_show_hide_and_persist(self):
        owner = _Owner()
        manager = owner.desktop_widgets
        for key in ("clock", "system", "focus", "network", "calendar", "note"):
            widget = manager.show(key)
            self.app.processEvents()
            self.assertTrue(manager.is_visible(key), key)
            self.assertTrue(widget.label.text(), key)
            # one family: accent header + accent-bordered glass card
            self.assertIn("#ff8800", widget.head.styleSheet(), key)
            self.assertIn("rgba(255,136,0,150)", widget.card.styleSheet(), key)
            self.assertEqual(widget.width(), 220, key)
        for key in ("system", "focus", "network", "calendar", "note"):
            manager.hide(key)
        saved = json.loads(owner.ui_settings.data["widget_settings"])
        self.assertTrue(saved["desktop_widgets"]["clock"]["visible"])
        manager.hide("clock")
        self.assertFalse(manager.is_visible("clock"))
        saved = json.loads(owner.ui_settings.data["widget_settings"])
        self.assertFalse(saved["desktop_widgets"]["clock"]["visible"])

    def test_focus_timer_click_starts_and_pauses(self):
        owner = _Owner()
        timer = owner.desktop_widgets.show("focus")
        self.assertIn("25:00", timer.label.text())
        timer.clicked()
        self.assertTrue(timer.running)
        timer.clicked()
        self.assertFalse(timer.running)
        timer.set_minutes(5)
        self.assertIn("05:00", timer.label.text())
        saved = json.loads(owner.ui_settings.data["widget_settings"])
        self.assertEqual(saved["desktop_widgets"]["focus"]["minutes"], 5)
        owner.desktop_widgets.hide("focus")

    def test_note_text_persists(self):
        owner = _Owner()
        note = owner.desktop_widgets.show("note")
        self.assertIn("Нажмите", note.label.text())
        note.settings_entry()["text"] = "Купить <молоко>"
        note.refresh()
        self.assertIn("Купить &lt;молоко&gt;", note.label.text())
        owner.desktop_widgets.hide("note")

    def test_restore_reopens_widgets_left_on_desktop(self):
        owner = _Owner()
        owner.widget_settings["desktop_widgets"] = {"system": {"visible": True, "position": {"x": 40, "y": 50}}}
        owner.desktop_widgets.restore()
        self.assertTrue(owner.desktop_widgets.is_visible("system"))
        self.assertFalse(owner.desktop_widgets.is_visible("clock"))
        owner.desktop_widgets.hide("system")

    def test_tile_drop_outside_window_places_widget_at_drop_point(self):
        owner = _Owner()
        owner.setGeometry(100, 100, 300, 300)
        tile = DesktopWidgetTile(owner, "clock", "Часы", "")
        tile.setParent(owner)
        self.assertFalse(tile.place_at(QPoint(150, 150)), "drop inside Jarvis is ignored")
        self.assertFalse(owner.desktop_widgets.is_visible("clock"))
        self.assertTrue(tile.place_at(QPoint(700, 400)))
        widget = owner.desktop_widgets.widgets["clock"]
        self.assertTrue(widget.isVisible())
        self.assertEqual(tile.button.text(), "УБРАТЬ")
        tile.toggle()
        self.assertFalse(widget.isVisible())

    def test_status_widget_goes_through_existing_owner_api(self):
        owner = _Owner()
        owner.desktop_widgets.show("status")
        self.assertTrue(owner.widget_settings["status_widget_enabled"])
        self.assertTrue(owner.desktop_widgets.is_visible("status"))
        owner.desktop_widgets.hide("status")
        self.assertFalse(owner.desktop_widgets.is_visible("status"))


if __name__ == "__main__":
    unittest.main()
