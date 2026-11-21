"""Weather settings and visual layout dialogs."""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from app.paths import BASE_DIR


class _WeatherEditorItem(QLabel):
    """One draggable element in the visual weather-card editor."""

    moved = Signal()

    def __init__(self, name, parent=None):
        super().__init__(parent)
        self.name = name
        self._drag_offset = None
        self.setCursor(Qt.OpenHandCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.position().toPoint()
            self.setCursor(Qt.ClosedHandCursor)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            position = self.pos() + event.position().toPoint() - self._drag_offset
            parent = self.parentWidget()
            if parent:
                x = max(0, min(position.x(), parent.width() - self.width()))
                y = max(0, min(position.y(), parent.height() - self.height()))
                self.move(x, y)
                self.moved.emit()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        self.setCursor(Qt.OpenHandCursor)
        super().mouseReleaseEvent(event)


class WeatherLayoutEditorDialog(QDialog):
    """Visual editor for the four independent weather-card elements."""

    def __init__(self, parent, settings):
        super().__init__(parent)
        self.setWindowTitle("ВИЗУАЛЬНАЯ НАСТРОЙКА ПОГОДЫ")
        self.resize(760, 520)
        self.weather = json.loads(json.dumps(settings or {}))
        self.items = {}
        self.spins = {}

        root = QVBoxLayout(self)
        title = QLabel("РАССТАНОВКА ПОГОДЫ")
        title.setObjectName("settingsTitle")
        root.addWidget(title)
        root.addWidget(QLabel("Перетаскивай элементы мышью прямо на карточке. Положение и размеры сохранятся в Jarvis."))

        body = QHBoxLayout()
        self.preview = QFrame()
        self.preview.setObjectName("weatherEditorPreview")
        self.preview.setFixedSize(440, 240)
        body.addWidget(self.preview, 0, Qt.AlignTop)

        controls = QGroupBox("ПАРАМЕТРЫ")
        form = QFormLayout(controls)
        fields = (
            ("Размер карточки — ширина", "card_width", 220, 160, 420),
            ("Размер карточки — высота", "card_height", 110, 80, 240),
            ("Город — размер", "city_font", 14, 8, 32),
            ("Градусы — размер", "temp_font", 16, 8, 36),
            ("Описание — размер", "desc_font", 12, 8, 28),
            ("Картинка — размер", "icon_size", 64, 24, 180),
        )
        for label, key, fallback, minimum, maximum in fields:
            spin = QSpinBox()
            spin.setRange(minimum, maximum)
            spin.setValue(int(self.weather.get(key, fallback)))
            spin.setSuffix(" px")
            self.spins[key] = spin
            form.addRow(label, spin)
            spin.valueChanged.connect(self._apply_sizes)
        body.addWidget(controls, 1)
        root.addLayout(body)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("СОХРАНИТЬ РАСКЛАДКУ")
        buttons.button(QDialogButtonBox.Cancel).setText("ОТМЕНА")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)
        self._build_preview()

    def _build_preview(self):
        card_w = int(self.weather.get("card_width", 220))
        card_h = int(self.weather.get("card_height", 110))
        self.preview.setFixedSize(max(440, card_w + 24), max(240, card_h + 24))
        card = QFrame(self.preview)
        card.setObjectName("weatherEditorCard")
        card.setGeometry(12, 12, card_w, card_h)
        self.editor_card = card
        values = (
            ("city", "Мурино", "city_font", 12, 8, 92, 24),
            ("temp", "10°C", "temp_font", 12, 42, 92, 28),
            ("desc", "пасмурно", "desc_font", 12, max(8, card_h - 28), 108, 24),
        )
        for name, text, font_key, default_x, default_y, default_w, default_h in values:
            item = _WeatherEditorItem(name, card)
            item.setText(text)
            item.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            item.setStyleSheet(f"color:white; font-size:{int(self.weather.get(font_key, 12))}px;")
            item.setGeometry(
                int(self.weather.get(f"{name}_x", default_x)),
                int(self.weather.get(f"{name}_y", default_y)),
                int(self.weather.get(f"{name}_w", default_w)),
                int(self.weather.get(f"{name}_h", default_h)),
            )
            item.moved.connect(self._remember_positions)
            item.show()
            self.items[name] = item

        icon = _WeatherEditorItem("icon", card)
        weather_dir = Path(BASE_DIR) / "assets" / "WEATHER"
        pixmap = QPixmap(str(weather_dir / "11.png"))
        if not pixmap.isNull():
            icon.setPixmap(pixmap.scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        icon.setAlignment(Qt.AlignCenter)
        icon_size = int(self.weather.get("icon_size", 64))
        icon.setGeometry(
            int(self.weather.get("icon_x", card_w - icon_size - 12)),
            int(self.weather.get("icon_y", (card_h - icon_size) // 2)),
            icon_size,
            icon_size,
        )
        icon.moved.connect(self._remember_positions)
        icon.show()
        self.items["icon"] = icon
        self._apply_sizes()

    def _apply_sizes(self):
        for name, key in (("city", "city_font"), ("temp", "temp_font"), ("desc", "desc_font")):
            item = self.items.get(name)
            if item:
                item.setStyleSheet(f"color:white; font-size:{self.spins[key].value()}px;")
        icon = self.items.get("icon")
        if icon:
            size = self.spins["icon_size"].value()
            icon.resize(size, size)
            pixmap = icon.pixmap()
            if pixmap and not pixmap.isNull():
                icon.setPixmap(pixmap.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def _remember_positions(self):
        for name, item in self.items.items():
            self.weather[f"{name}_x"] = item.x()
            self.weather[f"{name}_y"] = item.y()

    def values(self):
        self._remember_positions()
        for key, spin in self.spins.items():
            self.weather[key] = spin.value()
        for name, item in self.items.items():
            self.weather[f"{name}_w"] = item.width()
            self.weather[f"{name}_h"] = item.height()
        self.weather["card_width"] = self.spins["card_width"].value()
        self.weather["card_height"] = self.spins["card_height"].value()
        return self.weather


class WeatherSettingsDialog(QDialog):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.setWindowTitle("ПОГОДА")
        self.resize(560, 310)
        self.setModal(False)
        self.setAttribute(Qt.WA_TranslucentBackground, owner.visual_settings["transparent_background"])
        self.setWindowOpacity(owner.visual_settings["window_opacity"] / 100.0)
        self.setStyleSheet(owner.dialog_stylesheet())
        root = QVBoxLayout(self)
        title = QLabel("НАСТРОЙКИ ПОГОДЫ")
        title.setObjectName("settingsTitle")
        root.addWidget(title)
        form = QFormLayout()
        self.city = QLineEdit(str(owner.ui_settings.value("weather_city", "Мурино")))
        self.key = QLineEdit(str(owner.ui_settings.value("weather_api_key", "")))
        self.key.setEchoMode(QLineEdit.Password)
        self.status = QLabel("Ключ не показывается и не выводится в журнал.")
        self.status.setObjectName("settingsHint")
        form.addRow("Город", self.city)
        form.addRow("OpenWeather API key", self.key)
        root.addLayout(form)
        root.addWidget(self.status)
        self.save_button = QPushButton("ПРОВЕРИТЬ API И СОХРАНИТЬ")
        self.save_button.clicked.connect(self.validate_and_save)
        root.addWidget(self.save_button)
        layout = QPushButton("ОТКРЫТЬ ВИЗУАЛЬНЫЙ РЕДАКТОР")
        layout.clicked.connect(owner.open_weather_layout_editor)
        root.addWidget(layout)

    def validate_and_save(self):
        city, key = self.city.text().strip(), self.key.text().strip()
        self.owner._validate_and_save_weather(city, key, self.status, self.save_button)
