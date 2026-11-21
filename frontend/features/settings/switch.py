"""Figma-style provider ON/OFF switch."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QCheckBox


class ProviderSwitch(QCheckBox):
    """Figma-style provider switch independent from the global QSS theme."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(78, 28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setText("OFF")
        self.toggled.connect(lambda checked: (self.setText("ON" if checked else "OFF"), self.update()))

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        accent = QColor(getattr(self, "accent_color", "#00aaff"))
        if self.isChecked():
            track = QColor("#e4edf1")
            knob_x = 53
        else:
            track = QColor(0, 0, 0, 25)
            knob_x = 3
        painter.setBrush(track)
        painter.setPen(QPen(accent, 1))
        painter.drawRoundedRect(QRectF(1, 1, 76, 26), 13, 13)
        painter.setBrush(accent)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QRectF(knob_x, 3, 22, 22))
        painter.setPen(QColor("#17303a") if self.isChecked() else QColor("#ffffff"))
        painter.setFont(QFont(self.font().family(), 10, QFont.Weight.Bold))
        # Keep the state label in the free half of the track. Drawing it on
        # top of the knob clipped the text and made ON/OFF look identical at
        # small DPI scales.
        text_rect = QRectF(7 if self.isChecked() else 43, 3, 33, 22)
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, "ON" if self.isChecked() else "OFF")
