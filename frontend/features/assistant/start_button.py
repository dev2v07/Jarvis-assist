"""Jarvis START button with its existing pulse/ring artwork."""

import math

from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *


class StartButton(QPushButton):
    """START button with a restrained readable shadow and accent contour."""

    def __init__(self, text, text_color, accent_color, parent=None):
        super().__init__(text, parent)
        self.start_text_color = QColor(text_color)
        self.start_accent_color = QColor(accent_color)
        self.start_hovered = False
        self._decor_phase = 0.0
        self._decor_timer = QTimer(self)
        self._decor_timer.setInterval(50)
        self._decor_timer.timeout.connect(self._advance_decor)
        self._decor_timer.start()
        # START is mouse-driven. Keeping keyboard focus here makes the native
        # style draw a square focus rectangle around the circular button.
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAutoDefault(False)
        self.setDefault(False)

    def _advance_decor(self):
        if self.isVisible():
            self._decor_phase = (self._decor_phase + 5.0) % 360.0
            self.update()

    def set_text_color(self, color):
        parsed = QColor(color)
        if parsed.isValid():
            self.start_text_color = parsed
            self.update()

    def set_accent_color(self, color):
        parsed = QColor(color)
        if parsed.isValid():
            self.start_accent_color = parsed
            self.update()

    def enterEvent(self, event):
        self.start_hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.start_hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        option = QStyleOptionButton()
        self.initStyleOption(option)
        option.state &= ~QStyle.StateFlag.State_HasFocus
        text = option.text or self.text()
        option.text = ""
        self.style().drawControl(QStyle.CE_PushButton, option, painter, self)

        # The core follows the UI accent (it was a fixed blue): bright centre,
        # darker rim, same proportions as the original #00aaff look.
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        center = QPointF(self.rect().center())
        radius = min(self.width(), self.height()) / 2.0 - 10.0
        accent = QColor(self.start_accent_color)
        if not accent.isValid():
            accent = QColor(0, 170, 255)
        inner = accent.darker(110)
        middle = accent.darker(180)
        outer = accent.darker(420)
        inner.setAlpha(255)
        middle.setAlpha(245)
        outer.setAlpha(235)
        core = QRadialGradient(center, radius)
        core.setColorAt(0.0, inner)
        core.setColorAt(0.62, middle)
        core.setColorAt(1.0, outer)
        painter.setPen(Qt.NoPen)
        painter.setBrush(core)
        painter.drawEllipse(center, radius, radius)
        painter.restore()

        # Restore the original TECH-A START decoration: a soft outer glow,
        # two rotating dashed rings, small orbit dots and triangles.  This is
        # painted every 50 ms rather than baked into a static image.
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        center = QPointF(self.rect().center())
        radius = min(self.width(), self.height()) / 2.0 - 10.0
        glow = QRadialGradient(center, radius + 10)
        glow.setColorAt(0.0, QColor(self.start_accent_color.red(), self.start_accent_color.green(), self.start_accent_color.blue(), 90))
        glow.setColorAt(0.72, QColor(self.start_accent_color.red(), self.start_accent_color.green(), self.start_accent_color.blue(), 34))
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(center, radius + 10, radius + 10)

        circle = QPainterPath()
        circle.addEllipse(center, radius, radius)
        painter.setClipPath(circle)
        ring_pen = QPen(QColor(255, 255, 255, 145), 1.0)
        ring_pen.setStyle(Qt.PenStyle.DashLine)
        painter.setPen(ring_pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(center, radius * 0.58, radius * 0.58)
        solid_pen = QPen(QColor(255, 255, 255, 120), 1.0)
        painter.setPen(solid_pen)
        painter.drawArc(
            QRectF(center.x() - radius * 0.44, center.y() - radius * 0.44,
                   radius * 0.88, radius * 0.88),
            int((self._decor_phase + 20) * 16), int(250 * 16),
        )
        painter.setPen(QPen(QColor(255, 255, 255, 215), 1.5))
        for index in range(3):
            angle = math.radians(self._decor_phase + index * 120.0)
            point = QPointF(
                center.x() + math.cos(angle) * radius * 0.62,
                center.y() + math.sin(angle) * radius * 0.62,
            )
            painter.drawEllipse(point, 2.0, 2.0)
        for index in range(2):
            angle = math.radians(-self._decor_phase * 0.7 + index * 180.0)
            tip = QPointF(
                center.x() + math.cos(angle) * radius * 0.72,
                center.y() + math.sin(angle) * radius * 0.72,
            )
            painter.setBrush(QColor(255, 255, 255, 180))
            painter.setPen(Qt.NoPen)
            painter.drawPolygon(QPolygonF([
                tip,
                QPointF(tip.x() - 4, tip.y() + 7),
                QPointF(tip.x() + 4, tip.y() + 7),
            ]))
        painter.restore()

        painter.setFont(self.font())
        text_rect = self.rect()

        # Use an explicit opaque pen: if the platform style changes the
        # inherited palette the START label must remain readable.
        painter.setPen(QColor("#ffffff"))
        painter.drawText(text_rect, Qt.AlignCenter, text)

        # Dark offset shadow keeps START readable over the bright glass core.
        shadow = QColor(0, 0, 0, 225 if self.start_hovered else 210)
        painter.setPen(shadow)
        painter.drawText(
            text_rect.translated(0, 3 if self.start_hovered else 2),
            Qt.AlignCenter,
            text,
        )

        # A restrained accent contour adds separation without a heavy glow.
        contour = QColor(self.start_accent_color)
        contour.setAlpha(180 if self.start_hovered else 115)
        painter.setPen(contour)
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            painter.drawText(text_rect.translated(dx, dy), Qt.AlignCenter, text)

        painter.setPen(self.start_text_color)
        painter.drawText(text_rect, Qt.AlignCenter, text)


# ---------------- MAIN UI ----------------
