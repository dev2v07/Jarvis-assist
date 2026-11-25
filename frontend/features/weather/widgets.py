"""Detached weather card widgets."""

from __future__ import annotations

import json

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QMenu, QWidget


class WeatherCardFrame(QFrame):
    """Sidebar weather card that opens a separate desktop copy on click."""

    def __init__(self, owner, parent=None):
        super().__init__(parent)
        self.owner = owner
        self.setObjectName("miniCard")
        self.setCursor(Qt.PointingHandCursor)
        self._press_position = None

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_position = event.position().toPoint()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        # Consume the drag inside the card so the main Jarvis window cannot
        # interpret it as its own frameless-window move gesture.
        if self._press_position is not None and event.buttons() & Qt.MouseButton.LeftButton:
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            start = self._press_position
            self._press_position = None
            if start is not None and (event.position().toPoint() - start).manhattanLength() <= 6:
                self.owner.open_detached_weather()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class FloatingWeatherWidget(QWidget):
    """Independent weather card which stays available on the desktop."""

    def __init__(self, owner):
        super().__init__(None)
        self.owner = owner
        self._drag_offset = None
        self._scale = 1.0
        self.setObjectName("floatingWeather")
        self.setWindowTitle("Jarvis — погода")
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self.card = QFrame(self)
        self.card.setObjectName("miniCard")
        self.card.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.card.setStyleSheet(self._card_stylesheet())
        self.city = QLabel("Мурино", self.card)
        self.temp = QLabel("--°C", self.card)
        self.desc = QLabel("Загрузка...", self.card)
        self.icon = QLabel(self.card)
        for label in (self.city, self.temp, self.desc):
            label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            label.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.icon.setAlignment(Qt.AlignCenter)
        self.icon.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.apply_saved_size("medium")
        self.refresh_from_owner()

    def _card_stylesheet(self):
        opacity = max(0, min(100, int(
            self.owner.widget_settings.get("weather_detached_opacity", 96)
        )))
        glass_alpha = round(220 * opacity / 100)
        glass_alpha_soft = round(230 * opacity / 100)
        del glass_alpha, glass_alpha_soft
        # one look for every desktop widget (features/desktop_card_style.py)
        from features import desktop_card_style as card_style

        accent = str(getattr(self.owner, "accent_hex", "") or "#00aaff")
        return card_style.card_frame_stylesheet("QFrame#miniCard", accent, opacity)

    def refresh_from_owner(self):
        source = self.owner.widget_settings.get("weather", {})
        self.city.setText(self.owner.weather_city_label.text().upper())
        self.temp.setText(self.owner.weather_temp_label.text())
        self.desc.setText(self.owner.weather_desc_label.text())
        pixmap = self.owner.weather_icon.pixmap()
        if pixmap and not pixmap.isNull():
            self.icon.setPixmap(pixmap)
        self._source_settings = dict(source)
        self.apply_saved_size(getattr(self, "_size_name", "medium"))

    def closeEvent(self, event):
        # Explicit close from the widget menu disables restoration on restart.
        self.owner.set_detached_weather_visible(False)
        super().closeEvent(event)

    def apply_saved_size(self, size_name):
        self._size_name = size_name
        self.owner.widget_settings["weather_detached_size"] = size_name
        self.owner.ui_settings.setValue(
            "widget_settings", json.dumps(self.owner.widget_settings, ensure_ascii=False)
        )
        # 256x112 maps to the user's 125% Windows scale as 320x140 on screen.
        dimensions = {"small": (165, 83), "medium": (220, 110), "large": (256, 112)}
        # Transparency belongs to the frame only; the window and glass fill
        # stay fully rendered so text and the weather PNG do not fade.
        self.setWindowOpacity(1.0)
        source = getattr(self, "_source_settings", None) or self.owner.widget_settings.get("weather", {})
        base_w = int(source.get("card_width", 220))
        base_h = int(source.get("card_height", 110))
        width, height = dimensions.get(size_name, dimensions["medium"])
        self._scale_x = width / max(1, base_w)
        self._scale_y = height / max(1, base_h)
        self._scale = min(self._scale_x, self._scale_y)
        self.setFixedSize(width, height)
        self.card.setGeometry(0, 0, width, height)

        def scaled(key, fallback):
            scale = self._scale_y if key.endswith("_y") or key.endswith("_h") else self._scale_x
            return round(int(source.get(key, fallback)) * scale)

        # Same family as the other desktop cards: accent header (city), big
        # accent value (temperature), muted line (description), Segoe UI.
        from features import desktop_card_style as card_style

        accent = str(getattr(self.owner, "accent_hex", "") or "#00aaff")
        base = f"font-family:{card_style.FONT}; background:transparent; border:none;"
        self.city.setText(self.city.text().upper())
        self.city.setStyleSheet(
            f"{base} color:{accent}; font-size:{max(9, scaled('city_font', 14) - 4)}px; font-weight:700; letter-spacing:2px;"
        )
        self.temp.setStyleSheet(f"{base} color:{accent}; font-size:{scaled('temp_font', 16) + 8}px; font-weight:700;")
        self.desc.setStyleSheet(f"{base} color:{card_style.MUTED}; font-size:{scaled('desc_font', 12)}px;")
        for name, label, defaults in (
            ("city", self.city, (12, 8, 92, 24)),
            ("temp", self.temp, (12, 42, 92, 28)),
            ("desc", self.desc, (12, max(8, base_h - 28), 108, 24)),
        ):
            x, y, item_w, item_h = [scaled(f"{name}_{key}", value) for key, value in zip(("x", "y", "w", "h"), defaults)]
            label.setGeometry(x, y, item_w, item_h)
        icon_size = scaled("icon_size", 64)
        icon_x = scaled("icon_x", base_w - 64 - 12)
        icon_y = scaled("icon_y", (base_h - 64) // 2)
        self.icon.setGeometry(icon_x, icon_y, icon_size, icon_size)
        icon_pixmap = self.owner.weather_icon.pixmap()
        if icon_pixmap and not icon_pixmap.isNull():
            self.icon.setPixmap(icon_pixmap.scaled(icon_size, icon_size, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self.raise_()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            self.owner.save_detached_weather_position(self)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu.setStyleSheet(self.owner.dialog_stylesheet())
        size_menu = menu.addMenu("Размер")
        for label, size in (("Маленький", "small"), ("Средний", "medium"), ("Большой", "large")):
            action = size_menu.addAction(label)
            action.triggered.connect(lambda checked=False, value=size: self.apply_saved_size(value))
        opacity_menu = menu.addMenu("Прозрачность")
        for label, opacity in (("50%", 50), ("70%", 70), ("85%", 85), ("96%", 96), ("100%", 100)):
            action = opacity_menu.addAction(label)
            action.triggered.connect(
                lambda checked=False, value=opacity: self.owner.set_detached_weather_opacity(value)
            )
        menu.addSeparator()
        close_action = menu.addAction("Закрыть виджет")
        close_action.triggered.connect(self.close)
        menu.exec(event.globalPos())
        event.accept()
