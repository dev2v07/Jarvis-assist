"""Settings → «Виджеты»: drag any Jarvis widget onto the desktop.

Each widget is a tile.  Dragging the tile and releasing it outside the Jarvis
window places that widget on the desktop at the drop point; the button on the
tile does the same without dragging, or removes the widget again.
"""
from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout


class DesktopWidgetTile(QFrame):
    """A draggable tile; drop outside the main window = put on desktop."""

    def __init__(self, owner, key, title, hint):
        super().__init__()
        self.owner = owner
        self.key = key
        self._press = None
        self._dragging = False
        self.setObjectName("desktopWidgetTile")
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setMinimumHeight(118)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)
        name = QLabel(title)
        name.setObjectName("settingsCardTitle")
        name.setStyleSheet("font-size: 15px;")
        description = QLabel(hint)
        description.setObjectName("settingsHint")
        description.setWordWrap(True)
        self.state = QLabel()
        self.state.setObjectName("settingsHint")
        self.button = QPushButton()
        self.button.setObjectName("settingsTileButton")
        self.button.clicked.connect(self.toggle)
        # Labels may shrink and wrap: in a two-column grid inside the
        # settings panel a wide label or button pushed the right column
        # past the window edge.  State and button stack vertically.
        for label in (name, description, self.state):
            label.setWordWrap(True)
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            label.setMinimumWidth(0)
        self.button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.button.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self.setMinimumWidth(0)
        layout.addWidget(name)
        layout.addWidget(description)
        layout.addWidget(self.state)
        layout.addWidget(self.button)
        self.refresh()

    def manager(self):
        return self.owner.desktop_widgets

    def refresh(self):
        visible = self.manager().is_visible(self.key)
        self.state.setText("На рабочем столе" if visible else "Перетащите на рабочий стол")
        self.button.setText("УБРАТЬ" if visible else "НА РАБОЧИЙ СТОЛ")
        accent = getattr(self.owner, "accent_hex", "#00ebf5")
        border = accent if visible else "rgba(255,255,255,0.18)"
        self.setStyleSheet(
            f"QFrame#desktopWidgetTile {{ border: 1px solid {border}; border-radius: 12px;"
            " background: rgba(255,255,255,0.04); }"
        )

    def toggle(self):
        if self.manager().is_visible(self.key):
            self.manager().hide(self.key)
        else:
            self.manager().show(self.key)
        QTimer.singleShot(0, self.refresh)

    def place_at(self, global_point: QPoint) -> bool:
        """Drop handler: True when the widget was put on the desktop."""
        window = self.window()
        if window is not None and window.frameGeometry().contains(global_point):
            return False
        self.manager().show(self.key, at=global_point)
        self.refresh()
        return True

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press = event.globalPosition().toPoint()
            self._dragging = False
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._press is not None and (event.globalPosition().toPoint() - self._press).manhattanLength() > 12:
            if not self._dragging:
                self._dragging = True
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                self.owner.assistant_label.setText("Отпустите виджет за пределами окна Jarvis")
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._dragging:
            placed = self.place_at(QCursor.pos())
            self.owner.assistant_label.setText(
                "Виджет на рабочем столе" if placed else "Перетащите виджет за пределы окна Jarvis"
            )
        self._press = None
        self._dragging = False
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        super().mouseReleaseEvent(event)


def build_widgets_section(owner, section_page):
    tiles = []

    def widgets_inline(layout, edits, actions):
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)
        for index, (key, title, hint) in enumerate(owner.desktop_widgets.CATALOG):
            tile = DesktopWidgetTile(owner, key, title, hint)
            tiles.append(tile)
            grid.addWidget(tile, index // 2, index % 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        layout.addLayout(grid)
        tip = QLabel(
            "Виджет на рабочем столе можно двигать мышью. Правый клик по нему: «Убрать с рабочего стола»."
        )
        tip.setObjectName("settingsHint")
        tip.setWordWrap(True)
        layout.addWidget(tip)

    page = section_page(
        "ВИДЖЕТЫ",
        "Перетащите карточку за пределы окна Jarvis, и виджет появится на рабочем столе в этом месте.",
        extra_builder=widgets_inline,
    )
    owner.desktop_widget_tiles = tiles
    return page
