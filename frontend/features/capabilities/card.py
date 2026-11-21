"""Capability tile widget."""

from pathlib import Path

from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *


class CapabilityCard(QPushButton):
    """Clickable capability tile with a visual cue and independently styled state."""

    _IMAGE_BASE_GEOMETRY = QRect(13, 11, 96, 96)
    _IMAGE_HOVER_GEOMETRY = QRect(4, 2, 114, 114)

    def __init__(self, title: str, image_path: Path | None = None, parent=None):
        super().__init__(parent)
        self.setObjectName("capabilityCard")
        self.setProperty("available", False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(138)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 15)
        layout.setSpacing(10)
        text_layout = QVBoxLayout()
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(7)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("capabilityCardTitle")
        self.title_label.setWordWrap(True)
        self.title_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.status_label = QLabel("Проверка состояния…")
        self.status_label.setObjectName("capabilityCardStatus")
        self.status_label.setWordWrap(True)
        self.status_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        text_layout.addWidget(self.title_label)
        text_layout.addWidget(self.status_label)
        # Reserve the remaining card height for the future capability icon;
        # do not separate the status from the title with that empty space.
        text_layout.addStretch(1)
        layout.addLayout(text_layout, 1)

        self.image_slot = QWidget(self)
        self.image_slot.setObjectName("capabilityCardImageSlot")
        self.image_slot.setFixedSize(122, 118)
        self.image_label = QLabel(self.image_slot)
        self.image_label.setObjectName("capabilityCardImage")
        self.image_label.setGeometry(self._IMAGE_BASE_GEOMETRY)
        self.image_label.setScaledContents(True)
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        if image_path and image_path.is_file():
            self.image_label.setPixmap(QPixmap(str(image_path)))
        self._image_animation = QPropertyAnimation(self.image_label, b"geometry", self)
        self._image_animation.setDuration(170)
        self._image_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        layout.addWidget(self.image_slot, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

    def _animate_image(self, expanded: bool) -> None:
        if self.image_label.pixmap().isNull():
            return
        self._image_animation.stop()
        self._image_animation.setStartValue(self.image_label.geometry())
        self._image_animation.setEndValue(
            self._IMAGE_HOVER_GEOMETRY if expanded else self._IMAGE_BASE_GEOMETRY
        )
        self._image_animation.start()

    def enterEvent(self, event):
        self._animate_image(True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._animate_image(False)
        super().leaveEvent(event)

    def set_capability_state(self, name: str, available: bool, status: str) -> None:
        self.title_label.setText(name)
        prefix = "Доступно" if available else "Недоступно"
        detail = str(status or "нет данных").strip()
        self.status_label.setText(f"{prefix} · {detail}")
        self.setProperty("available", bool(available))
        self.style().unpolish(self)
        self.style().polish(self)
