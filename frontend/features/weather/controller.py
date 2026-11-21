"""Weather card, detached widget and OpenWeather API settings."""

from __future__ import annotations

import json
import os
from pathlib import Path

import requests
from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *

from app.api import API_ROOT
from app.paths import BASE_DIR
from features.weather.widgets import FloatingWeatherWidget


class WeatherMixin:
    """Weather UI/network behavior mixed into JarvisUI."""

    @staticmethod
    def _tech_weather_code(condition_id, icon_code):
        """Map OpenWeather conditions to the original TECH-A 0..47 icons."""
        condition_id = int(condition_id or 0)
        is_night = str(icon_code or "").endswith("n")

        if 200 <= condition_id <= 232:
            return 37 if condition_id in (200, 201, 230, 231) else 38
        if 300 <= condition_id <= 321:
            return 9
        if condition_id == 511:
            return 10
        if 500 <= condition_id <= 504:
            return 12
        if 520 <= condition_id <= 531:
            return 40 if condition_id in (520, 521, 522) else 11
        if 600 <= condition_id <= 602:
            return 13 if condition_id == 600 else (41 if condition_id == 602 else 16)
        if 611 <= condition_id <= 616:
            return 18
        if 620 <= condition_id <= 622:
            return 42 if condition_id == 621 else 14
        if condition_id == 781:
            return 0
        if condition_id in (701, 711, 721, 731, 741, 751, 761, 762, 771):
            if condition_id == 741:
                return 20
            if condition_id in (721, 731, 751, 761):
                return 21 if condition_id == 721 else 19
            if condition_id == 711:
                return 22
            return 23
        if condition_id == 800:
            return 31 if is_night else 32
        if condition_id == 801:
            return 29 if is_night else 30
        if condition_id == 802:
            return 29 if is_night else 30
        if condition_id in (803, 804):
            return 27 if is_night else 28
        return None

    @classmethod
    def _load_tech_weather_icon(cls, condition_id, icon_code):
        code = cls._tech_weather_code(condition_id, icon_code)
        weather_dir = Path(BASE_DIR) / "assets" / "WEATHER"
        icon_path = weather_dir / f"{code}.png" if code is not None else weather_dir / "na.png"
        if not icon_path.is_file():
            icon_path = weather_dir / "na.png"
        pixmap = QPixmap(str(icon_path))
        return pixmap, code, icon_path.name

    def open_detached_weather(self):
        """Show a desktop copy while keeping the sidebar card untouched."""
        self.set_detached_weather_visible(True)
        floating = getattr(self, "detached_weather", None)
        if floating is None:
            floating = FloatingWeatherWidget(self)
            self.detached_weather = floating
            floating.apply_saved_size(self.widget_settings.get("weather_detached_size", "medium"))
            position = self.widget_settings.get("weather_detached_position", {})
            if isinstance(position, dict) and {"x", "y"}.issubset(position):
                floating.move(int(position["x"]), int(position["y"]))
            else:
                screen = QApplication.primaryScreen()
                available = screen.availableGeometry() if screen else QRect(0, 0, 1280, 850)
                floating.move(available.right() - floating.width() - 30, available.top() + 120)
        floating.refresh_from_owner()
        floating.show()
        floating.raise_()
        floating.activateWindow()

    def set_detached_weather_visible(self, visible):
        self.widget_settings["weather_detached_visible"] = bool(visible)
        self.ui_settings.setValue(
            "widget_settings", json.dumps(self.widget_settings, ensure_ascii=False)
        )

    def save_detached_weather_position(self, widget):
        self.widget_settings["weather_detached_position"] = {
            "x": widget.x(), "y": widget.y()
        }
        self.ui_settings.setValue(
            "widget_settings", json.dumps(self.widget_settings, ensure_ascii=False)
        )

    def set_detached_weather_opacity(self, opacity):
        value = max(35, min(100, int(opacity)))
        self.widget_settings["weather_detached_opacity"] = value
        self.ui_settings.setValue(
            "widget_settings", json.dumps(self.widget_settings, ensure_ascii=False)
        )
        if getattr(self, "detached_weather", None) is not None:
            self.detached_weather.setWindowOpacity(1.0)
            self.detached_weather.card.setStyleSheet(self.detached_weather._card_stylesheet())

    def apply_weather_card_settings(self):
        """Apply saved visual positions and scales to the live weather card."""
        card = getattr(self, "weather_card", None)
        if card is None:
            return
        values = self.widget_settings.get("weather", {})
        card_width = int(values.get("card_width", 220))
        card_height = int(values.get("card_height", 110))
        card.setFixedSize(card_width, card_height)
        labels = (
            ("city", self.weather_city_label, "city_font", 14, 12, 8, 92, 24),
            ("temp", self.weather_temp_label, "temp_font", 16, 12, 42, 92, 28),
            ("desc", self.weather_desc_label, "desc_font", 12, 12, 82, 108, 24),
        )
        for name, label, font_key, default_font, default_x, default_y, default_w, default_h in labels:
            font_size = int(values.get(font_key, default_font))
            label.setStyleSheet(f"color:white; font-size:{font_size}px;")
            label.setGeometry(
                int(values.get(f"{name}_x", default_x)),
                int(values.get(f"{name}_y", default_y)),
                int(values.get(f"{name}_w", default_w)),
                int(values.get(f"{name}_h", default_h)),
            )
        icon_size = int(values.get("icon_size", 64))
        self.weather_icon.setGeometry(
            int(values.get("icon_x", card_width - icon_size - 12)),
            int(values.get("icon_y", (card_height - icon_size) // 2)),
            icon_size,
            icon_size,
        )
        current_pixmap = self.weather_icon.pixmap()
        if current_pixmap and not current_pixmap.isNull():
            self.weather_icon.setPixmap(
                current_pixmap.scaled(icon_size, icon_size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )
        card.raise_()
        self.weather_icon.raise_()
        self.weather_city_label.raise_()
        self.weather_temp_label.raise_()
        self.weather_desc_label.raise_()

    def load_weather(self):
        self._weather_generation += 1
        generation = self._weather_generation
        api_key = str(self.ui_settings.value("weather_api_key", "")).strip() or os.getenv("OPENWEATHER_API_KEY") or self._read_local_env_value(
            "OPENWEATHER_API_KEY"
        )
        if not api_key:
            self.weather_city_label.setText("Мурино")
            self.weather_temp_label.setText("--°C")
            self.weather_desc_label.setText("обновление...")
            city = str(self.ui_settings.value("weather_city", "")).strip() or "Мурино"
            self._run_network_operation(
                "weather-open-meteo",
                lambda data: self._apply_weather_result(data, generation),
                lambda error: self._weather_fetch_failed(error, generation),
                payload={"city": city},
            )
            return
        city = str(self.ui_settings.value("weather_city", "")).strip() or os.getenv("WEATHER_CITY") or self._read_local_env_value(
            "WEATHER_CITY"
        )
        self.weather_desc_label.setText("загрузка...")
        self._run_network_operation(
            "weather",
            lambda data: self._apply_weather_result(data, generation),
            lambda error: self._weather_fetch_failed(error, generation),
            payload={"city": city, "api_key": api_key},
        )

    def _apply_weather_result(self, data, generation):
        if generation != self._weather_generation:
            return
        self._weather_retry_count = 0
        if hasattr(self, "_weather_retry_timer"):
            self._weather_retry_timer.stop()
        pixmap, _, _ = self._load_tech_weather_icon(data.get("condition_id"), data.get("icon_code"))
        self.weather_icon.setPixmap(
            pixmap.scaled(56, 56, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        )
        self.weather_city_label.setText(str(data["city"]))
        self.weather_temp_label.setText(f"{data['temp']}°C")
        self.weather_desc_label.setText(str(data["description"]))
        if getattr(self, "detached_weather", None) is not None:
            self.detached_weather.refresh_from_owner()

    def _weather_fetch_failed(self, _error, generation):
        if generation != self._weather_generation:
            return
        self.weather_city_label.setText("Мурино")
        self.weather_temp_label.setText("--°C")
        if self._weather_retry_count < 3:
            self._weather_retry_count += 1
            self.weather_desc_label.setText("недоступна, повтор...")
            if hasattr(self, "_weather_retry_timer"):
                self._weather_retry_timer.start(60000)
        else:
            self.weather_desc_label.setText("недоступна")
        if getattr(self, "detached_weather", None) is not None:
            self.detached_weather.refresh_from_owner()

    def _validate_and_save_weather(self, city, key, status, button):
        if not city or not key:
            status.setText("Укажи город и API key.")
            return
        button.setEnabled(False)
        status.setText("Проверка подключения...")

        def success(data):
            self.ui_settings.setValue("weather_city", city)
            self.ui_settings.setValue("weather_api_key", key)
            self.ui_settings.sync()
            self._weather_generation += 1
            self._apply_weather_result(data, self._weather_generation)
            button.setEnabled(True)
            status.setText("Проверка успешна. Погода обновлена.")

        def failure(_error):
            button.setEnabled(True)
            status.setText("Проверка не пройдена: проверь город или API key.")

        self._run_network_operation(
            "weather-validate", success, failure,
            payload={"city": city, "api_key": key},
        )
