"""Floating GAME COACH window and its drag header."""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtWidgets import QFrame, QVBoxLayout, QWidget


class GameHeaderBar(QFrame):
    """Drag handle for the frameless GAME COACH window."""

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            handle = self.window().windowHandle()
            if handle is not None and handle.startSystemMove():
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        window = self.window()
        if window.isMaximized():
            window.showNormal()
        else:
            window.showMaximized()
        event.accept()


class GameCoachWindow(QWidget):
    """Independent floating GAME COACH window with a Jarvis glass surface.

    It deliberately owns no game state: the owner (JarvisUI) keeps the
    functional mode, the chat session and the saved geometry.  Closing this
    window deactivates GAME mode; minimizing it does not.
    """

    def __init__(self, owner):
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.owner = owner
        self.setWindowTitle("JARVIS / GAME COACH")
        self.setObjectName("gameWindowRoot")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowOpacity(1.0)
        self.setMinimumSize(300, 440)
        self.resize(340, 900)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.content = owner._build_game_page(window_controls=True)
        outer.addWidget(self.content)
        self.content.installEventFilter(self)
        if getattr(owner, "game_panel", None) is not None:
            owner.game_panel.installEventFilter(self)

        self._geometry_timer = QTimer(self)
        self._geometry_timer.setSingleShot(True)
        self._geometry_timer.setInterval(250)
        self._geometry_timer.timeout.connect(owner._save_game_window_geometry)

    def schedule_geometry_save(self):
        if self.isVisible() and not self.isMinimized():
            self._geometry_timer.start()

    def _resize_edges(self, position):
        margin = 8
        width, height = self.width(), self.height()
        edges = Qt.Edge(0)
        if position.x() <= margin:
            edges |= Qt.Edge.LeftEdge
        elif position.x() >= width - margin:
            edges |= Qt.Edge.RightEdge
        if position.y() <= margin:
            edges |= Qt.Edge.TopEdge
        elif position.y() >= height - margin:
            edges |= Qt.Edge.BottomEdge
        return edges if edges != Qt.Edge(0) else None

    def eventFilter(self, watched, event):
        targets = (self.content, getattr(self.owner, "game_panel", None))
        if watched in targets and event.type() == QEvent.Type.MouseButtonPress:
            if event.button() == Qt.MouseButton.LeftButton:
                edges = self._resize_edges(event.position().toPoint())
                handle = self.windowHandle()
                if edges is not None and handle is not None and handle.startSystemResize(edges):
                    return True
        return super().eventFilter(watched, event)

    def moveEvent(self, event):
        super().moveEvent(event)
        self.schedule_geometry_save()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.schedule_geometry_save()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            self.schedule_geometry_save()

    def closeEvent(self, event):
        self.owner._save_game_window_geometry()
        self.owner._deactivate_game_mode_from_window()
        event.accept()
