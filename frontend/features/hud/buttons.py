"""HUD/panel button widgets."""

from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *


class RotatablePanelButton(QPushButton):
    """Text panel button whose label can be tilted without rotating its hitbox."""

    angleChanged = Signal(float)
    fontSizeChanged = Signal(int)

    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.panel_angle = 0.0
        self.panel_font_size = 10
        self._panel_hover = 0.0
        self._panel_press = 0.0
        self._panel_effect = QGraphicsColorizeEffect(self)
        self._panel_effect.setColor(QColor("#00EBF5"))
        self._panel_effect.setStrength(0.0)
        self.setGraphicsEffect(self._panel_effect)
        self._panel_animations = {}

    def _animate_panel_state(self, state, target, duration=150):
        current = float(getattr(self, f"_panel_{state}"))
        animation = QVariantAnimation(self)
        animation.setStartValue(current)
        animation.setEndValue(float(target))
        animation.setDuration(duration)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.valueChanged.connect(
            lambda value, name=state: self._set_panel_state(name, float(value))
        )
        self._panel_animations[state] = animation
        animation.start()

    def _set_panel_state(self, state, value):
        setattr(self, f"_panel_{state}", value)
        strength = min(1.0, max(self._panel_hover * 0.78, self._panel_press))
        self._panel_effect.setStrength(strength)
        self.update()

    def enterEvent(self, event):
        self._animate_panel_state("hover", 1.0)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._animate_panel_state("hover", 0.0)
        self._animate_panel_state("press", 0.0, 90)
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        self._animate_panel_state("press", 1.0, 90)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self._animate_panel_state("press", 0.0, 130)

    def set_panel_angle(self, angle):
        self.panel_angle = max(-45.0, min(45.0, float(angle)))
        self.update()

    def set_panel_font_size(self, size):
        self.panel_font_size = max(6, min(14, int(size)))
        font = QFont(self.font())
        font.setPointSize(self.panel_font_size)
        self.setFont(font)
        self.update()

    def wheelEvent(self, event):
        if self.property("calibrationEnabled"):
            step = 2 if event.angleDelta().y() > 0 else -2
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                self.set_panel_font_size(self.panel_font_size + (1 if step > 0 else -1))
                self.fontSizeChanged.emit(self.panel_font_size)
            else:
                self.set_panel_angle(self.panel_angle + step)
                self.angleChanged.emit(self.panel_angle)
            event.accept()
            return
        super().wheelEvent(event)

    def paintEvent(self, event):
        option = QStyleOptionButton()
        self.initStyleOption(option)
        text = option.text
        option.text = ""

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.style().drawControl(QStyle.ControlElement.CE_PushButton, option, painter, self)

        painter.translate(self.rect().center())
        painter.rotate(self.panel_angle)
        press_scale = 1.0 - (self._panel_press * 0.06)
        painter.scale(press_scale, press_scale)
        painter.setPen(QColor(self.property("panelTextColor") or "#ffffff"))
        painter.setFont(self.font())
        painter.drawText(
            QRectF(-self.width() / 2, -self.height() / 2, self.width(), self.height()),
            Qt.AlignmentFlag.AlignCenter,
            text,
        )
        painter.end()


# ---------------- MESSAGE BUBBLE ----------------


class TechActionButton(QToolButton):
    """Rainmeter-like three-state sprite button without a Qt hover overlay."""

    def __init__(self, static_frame, hover_frame, pressed_frame, parent=None):
        super().__init__(parent)
        self.static_frame = static_frame
        self.hover_frame = hover_frame
        self.pressed_frame = pressed_frame
        self.setIcon(QIcon(self.static_frame))
        self.setIconSize(self.static_frame.size())
        self.setMouseTracking(True)

    def enterEvent(self, event):
        self.setIcon(QIcon(self.hover_frame))
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.setIcon(QIcon(self.static_frame))
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        self.setIcon(QIcon(self.pressed_frame))
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self.setIcon(QIcon(self.hover_frame if self.underMouse() else self.static_frame))


class AnimatedPanelIconButton(QToolButton):
    """Lower HUD icon with a borderless cyan hover/press animation."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._panel_hover = 0.0
        self._panel_press = 0.0
        self._panel_base_icon_size = QSize(18, 18)
        self._panel_effect = QGraphicsColorizeEffect(self)
        self._panel_effect.setColor(QColor("#00EBF5"))
        self._panel_effect.setStrength(0.0)
        self.setGraphicsEffect(self._panel_effect)
        self._panel_animations = {}

    def setIconSize(self, size):
        self._panel_base_icon_size = QSize(size)
        super().setIconSize(size)

    def _animate_panel_state(self, state, target, duration=150):
        current = float(getattr(self, f"_panel_{state}"))
        animation = QVariantAnimation(self)
        animation.setStartValue(current)
        animation.setEndValue(float(target))
        animation.setDuration(duration)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.valueChanged.connect(
            lambda value, name=state: self._set_panel_state(name, float(value))
        )
        self._panel_animations[state] = animation
        animation.start()

    def _set_panel_state(self, state, value):
        setattr(self, f"_panel_{state}", value)
        strength = max(self._panel_hover * 0.82, self._panel_press)
        self._panel_effect.setStrength(min(1.0, strength))
        scale = 1.0 + self._panel_hover * 0.12 - self._panel_press * 0.10
        base = self._panel_base_icon_size
        super().setIconSize(QSize(round(base.width() * scale), round(base.height() * scale)))

    def enterEvent(self, event):
        self._animate_panel_state("hover", 1.0)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._animate_panel_state("hover", 0.0)
        self._animate_panel_state("press", 0.0, 90)
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        self._animate_panel_state("press", 1.0, 90)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self._animate_panel_state("press", 0.0, 130)
