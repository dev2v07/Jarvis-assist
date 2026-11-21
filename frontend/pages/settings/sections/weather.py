"""Settings section."""
from __future__ import annotations

import json
import os
from pathlib import Path

from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *


def build_weather_section(owner, section_page):
    def weather_inline(layout, edits, actions):
        status = QLabel("Ключ проверяется запросом к OpenWeather и не выводится в журнал.")
        status.setObjectName("settingsHint")
        button = QPushButton("ПРОВЕРИТЬ API И СОХРАНИТЬ")
        def save_weather():
            city = edits["weather_city"].text().strip()
            key = edits["weather_api_key"].text().strip()
            owner._validate_and_save_weather(city, key, status, button)
        button.clicked.connect(save_weather)
        layout.addWidget(status)
        actions.addWidget(button)
    section_page("ПОГОДА", "OpenWeather API, город и визуальная настройка карточки.", owner.open_weather_settings, fields=(("weather_city", "Город", "Мурино"), ("weather_api_key", "OpenWeather API key", "")), extra_builder=weather_inline)
