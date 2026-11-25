"""Chat message and session item widgets."""

import os

from app.paths import BASE_DIR

from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *


class MessageBubble(QWidget):

    def __init__(self, text, user):
        super().__init__()

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 5, 10, 5)

        self.label = QLabel(text)
        self.label.setMaximumWidth(120)
        self.label.setWordWrap(False)
        self.label.setTextInteractionFlags(Qt.NoTextInteraction)
        self.label.setStyleSheet("""
        color:white;
        font-size:13px;
        """)
        self.label.setWordWrap(True)
        self.label.setMaximumWidth(800)
        self.label.adjustSize()

        self.label.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Maximum)
        self.label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        

        if user:

            self.label.setStyleSheet("""
            QLabel{
                background:#EAEAEA;
                color:black;
                padding:8px 14px;
                border-radius:14px 14px 4px 14px;
            }
            """)

            layout.addStretch()
            layout.addWidget(self.label)

        else:

            self.label.setStyleSheet("""
            QLabel{
                background:#2E89FF;
                color:white;
                padding:8px 14px;
                border-radius:14px 14px 14px 4px;
            }
            """)

            layout.addWidget(self.label)
            layout.addStretch()

        # анимация появления
        self.anim = QPropertyAnimation(self, b"windowOpacity")
        self.anim.setDuration(200)
        self.anim.setStartValue(0)
        self.anim.setEndValue(1)
        self.anim.start()

# ---------------- CHAT ITEM WIDGET ----------------


class ChatItemWidget(QWidget):

    def __init__(self, text, pinned=False, mode=None):
        super().__init__()
        self.setObjectName("chatItem")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAutoFillBackground(False)
        self.setStyleSheet("""
            QWidget#chatItem {
                background: rgba(255,255,255,0.07);
                border: none;
                border-radius: 10px;
            }
            QWidget#chatItem:hover {
                background: rgba(255,255,255,0.12);
                border-radius: 10px;
            }
        """)
        self.setFixedHeight(26)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 0, 7, 0)
        layout.setSpacing(4)

        self.label = QLabel(text)
        self.label.setStyleSheet("color:white;font-size:10px;")
        self.label.setMinimumWidth(0)
        self.label.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)

        self.pin = QLabel()
        self.pin.setFixedSize(12,12)

        self.mode_label = QLabel(
            {"SELF_LEARNING": "SELF-LEARNING", "PSYCHOLOGIST": "ПСИХОЛОГ"}.get(str(mode or "").upper(), "")
        )
        self.mode_label.setStyleSheet("color:#00AAFF;font-size:7px;font-weight:600;")
        self.mode_label.setVisible(bool(self.mode_label.text()))

        self.unread_dot = QLabel()
        self.unread_dot.setObjectName("chatUnreadDot")
        self.unread_dot.setFixedSize(8, 8)
        self.unread_dot.setStyleSheet(
            "background:#00AAFF; border:none; border-radius:4px;"
        )
        self.unread_dot.setToolTip("Есть новый ответ")
        self.unread_dot.hide()

        if pinned:
            pin_path = os.path.join(BASE_DIR,"assets","pin.svg")
            self.pin.setPixmap(QIcon(pin_path).pixmap(12,12))

        self.menu_btn = QPushButton("⋯")
        self.menu_btn.setFixedSize(20,20)
        self.menu_btn.hide()

        self.menu_btn.setStyleSheet("""
        QPushButton{
            background:transparent;
            border:none;
            color:#aaa;
        }
        QPushButton:hover{
            color:white;
        }
        """)

        layout.addWidget(self.label)
        layout.addWidget(self.mode_label)
        layout.addStretch()
        layout.addWidget(self.unread_dot)
        layout.addWidget(self.pin)
        layout.addWidget(self.menu_btn)

        self._active = False
        self._accent = "#00AAFF"
        self._unread = False

    def set_active(self, active: bool, accent: str) -> None:
        """Visually mark the chat bound to the current voice/text context."""
        self._active = bool(active)
        self._accent = str(accent or "#00AAFF")
        self.label.setStyleSheet(
            f"color:{self._accent if self._active else '#FFFFFF'};"
            f"font-size:10px; font-weight:{'700' if self._active else '400'};"
        )
        if self.mode_label.isVisible():
            self.mode_label.setStyleSheet(
                f"color:{self._accent}; font-size:7px; font-weight:600;"
            )
        self.update()

    def set_unread(self, unread: bool, accent: str = "#00AAFF") -> None:
        """Show a compact unread marker for a response received off-screen."""
        color = str(accent or "#00AAFF")
        self._unread = bool(unread)
        self.unread_dot.setStyleSheet(
            f"background:{color}; border:none; border-radius:4px;"
        )
        self.unread_dot.setVisible(self._unread and not self._active)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        # Keep the antialiased active outline fully inside the list viewport.
        rect = self.rect().adjusted(1, 1, -2, -2)
        painter.setPen(Qt.PenStyle.NoPen)
        if self._active:
            painter.setBrush(QColor(self._accent))
            painter.setOpacity(0.22)
            painter.drawRoundedRect(rect, 10, 10)
            painter.setOpacity(1.0)
            painter.setPen(QPen(QColor(self._accent), 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(rect, 10, 10)
        else:
            painter.setBrush(QColor(255, 255, 255, 30 if self.underMouse() else 18))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(rect, 10, 10)
        super().paintEvent(event)


# ---------------- TECH-A BUTTON ----------------


class OpaqueWebSurface(QFrame):
    """Opaque host that clips QtWebEngine's fractional-DPI edge pixels."""

    _EDGE_OVERSCAN = 2

    def __init__(self, view, parent=None):
        super().__init__(parent)
        self._view = view
        self._view.setParent(self)
        self.setObjectName("chatWebSurface")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.setAutoFillBackground(True)
        self.setStyleSheet(
            "QFrame#chatWebSurface{background:#121212; border:none;}"
        )
        surface_palette = self.palette()
        surface_palette.setColor(QPalette.ColorRole.Window, QColor("#121212"))
        self.setPalette(surface_palette)

    def resizeEvent(self, event):
        """Push the native WebEngine right/bottom compositor edge outside the clip."""
        bleed = self._EDGE_OVERSCAN
        self._view.setGeometry(0, 0, self.width() + bleed, self.height() + bleed)
        super().resizeEvent(event)
