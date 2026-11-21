"""Regression test for the extracted detached weather widget."""

from __future__ import annotations

import unittest

from PySide6.QtWidgets import QApplication, QLabel, QWidget

from frontend.features.weather.controller import WeatherMixin


class _Settings:
    def __init__(self):
        self.data = {}

    def value(self, key, default=None):
        return self.data.get(key, default)

    def setValue(self, key, value):
        self.data[key] = value


class _WeatherOwner(QWidget):
    open_detached_weather = WeatherMixin.open_detached_weather

    def __init__(self):
        super().__init__()
        self.widget_settings = {
            "weather_detached_size": "medium",
            "weather_detached_position": {},
            "weather": {},
        }
        self.visual_settings = {"glass_enabled": True}
        self.ui_settings = _Settings()
        self.weather_city_label = QLabel("Мурино")
        self.weather_temp_label = QLabel("1°C")
        self.weather_desc_label = QLabel("пасмурно")
        self.weather_icon = QLabel()
        self.detached_weather = None
        self.detached_visible = None

    def set_detached_weather_visible(self, visible):
        self.detached_visible = bool(visible)

    def save_detached_weather_position(self, _widget):
        pass

    def set_detached_weather_opacity(self, _opacity):
        pass

    def dialog_stylesheet(self):
        return ""


class WeatherWidgetRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_detached_weather_widget_opens(self):
        owner = _WeatherOwner()
        owner.open_detached_weather()
        self.app.processEvents()
        self.assertIsNotNone(owner.detached_weather)
        self.assertTrue(owner.detached_weather.isVisible())
        self.assertTrue(owner.detached_visible)
        owner.detached_weather.close()
