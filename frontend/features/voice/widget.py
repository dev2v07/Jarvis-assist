"""Floating, always-available voice status overlay."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QGraphicsDropShadowEffect,
    QLabel,
    QMenu,
    QVBoxLayout,
    QWidget,
)


class FloatingVoiceStatusWidget(QWidget):
    """Small always-available, draggable voice status overlay."""

    def __init__(self, owner):
        super().__init__(None)
        self.owner = owner
        self._drag_offset = None
        self.setObjectName("floatingVoiceStatus")
        self.setWindowTitle("Jarvis — состояние")
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(320, 140)

        self.label = QLabel(self)
        self.label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.label.setWordWrap(True)
        self.label.setMargin(12)
        self.label.setText("Состояние: выключен\nСлышит: —\nОтвет: —\nОшибка: —")
        self.shadow = QGraphicsDropShadowEffect(self.label)
        self.shadow.setBlurRadius(9)
        self.shadow.setColor(QColor(0, 190, 235, 48))
        self.shadow.setOffset(0, 0)
        self.label.setGraphicsEffect(self.shadow)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.label)

    def refresh_style(self):
        """Use the same glass/accent tokens as the main Jarvis window."""
        self.label.setStyleSheet(self.owner.status_widget_stylesheet())
        self.setWindowOpacity(self.owner.visual_settings["window_opacity"] / 100.0)

    def set_status_text(self, text):
        self.label.setText(text)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            self.owner.save_status_widget_position(self)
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
        for label, size in (
            ("Маленький", "small"),
            ("Средний", "medium"),
            ("Большой", "large"),
        ):
            action = size_menu.addAction(label)
            action.triggered.connect(lambda checked=False, value=size: self.owner.set_status_widget_size(value))
        menu.addSeparator()
        close_action = menu.addAction("Закрыть виджет")
        close_action.triggered.connect(self.owner.close_status_widget)
        menu.exec(event.globalPos())
        event.accept()
