"""System tray and single-instance activation for the desktop client."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtNetwork import QLocalServer
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from instance_activation import ACTIVATION_SERVER_NAME


class TrayManager(QObject):
    """Owns the tray icon, its menu and the local activation endpoint."""

    exit_requested = Signal()
    open_requested = Signal()

    def __init__(self, window, icon_path: str | Path, app: QApplication | None = None, server_name: str = ACTIVATION_SERVER_NAME):
        super().__init__(window)
        self.window = window
        self.app = app or QApplication.instance()
        self.icon_path = str(icon_path)
        self.server_name = server_name
        self.available = bool(QSystemTrayIcon.isSystemTrayAvailable())
        self.tray_icon: QSystemTrayIcon | None = None
        self.menu: QMenu | None = None
        self.open_action: QAction | None = None
        self.hide_action: QAction | None = None
        self.exit_action: QAction | None = None
        self.activation_server: QLocalServer | None = None
        self._start_activation_server()
        if self.available:
            self._create_tray()

    # ------------------------------------------------------------------
    # setup
    # ------------------------------------------------------------------

    def _create_tray(self) -> None:
        self.tray_icon = QSystemTrayIcon(QIcon(self.icon_path), self)
        self.tray_icon.setToolTip("Jarvis Assistant")
        self.menu = QMenu(self.window)
        self.open_action = QAction("Открыть Jarvis", self.menu)
        self.hide_action = QAction("Скрыть Jarvis", self.menu)
        self.exit_action = QAction("Выход", self.menu)
        self.open_action.triggered.connect(self.show_window)
        self.hide_action.triggered.connect(self.hide_window)
        self.exit_action.triggered.connect(self.exit_requested.emit)
        self.menu.addAction(self.open_action)
        self.menu.addAction(self.hide_action)
        self.menu.addSeparator()
        self.menu.addAction(self.exit_action)
        self.tray_icon.setContextMenu(self.menu)
        self.tray_icon.activated.connect(self._on_activated)
        self.tray_icon.show()

    def _start_activation_server(self) -> None:
        QLocalServer.removeServer(self.server_name)
        self.activation_server = QLocalServer(self)
        self.activation_server.newConnection.connect(self._accept_activation)
        self.activation_server.listen(self.server_name)

    # ------------------------------------------------------------------
    # actions
    # ------------------------------------------------------------------

    def show_window(self) -> None:
        self.open_requested.emit()
        window = self.window
        if window.isMinimized():
            window.showNormal()
        else:
            window.show()
        window.raise_()
        window.activateWindow()

    def hide_window(self) -> None:
        self.window.hide()

    def _on_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.show_window()

    def _accept_activation(self) -> None:
        if self.activation_server is None:
            return
        while self.activation_server.hasPendingConnections():
            socket = self.activation_server.nextPendingConnection()
            if socket is None:
                continue
            try:
                socket.waitForReadyRead(100)
                socket.readAll()
            finally:
                socket.disconnectFromServer()
                socket.deleteLater()
        self.show_window()

    def shutdown(self) -> None:
        if self.tray_icon is not None:
            self.tray_icon.hide()
            self.tray_icon.setContextMenu(None)
            self.tray_icon.deleteLater()
            self.tray_icon = None
        if self.menu is not None:
            self.menu.deleteLater()
            self.menu = None
        if self.activation_server is not None:
            self.activation_server.close()
            QLocalServer.removeServer(self.server_name)
            self.activation_server.deleteLater()
            self.activation_server = None
        self.open_action = None
        self.hide_action = None
        self.exit_action = None
