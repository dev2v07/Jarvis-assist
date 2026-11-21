"""Local, same-user activation channel for the single Jarvis desktop instance."""

from __future__ import annotations

from PySide6.QtNetwork import QLocalSocket


ACTIVATION_SERVER_NAME = "JarvisAssistantActivate"


def request_existing_instance_activation(
    timeout_ms: int = 1200,
    server_name: str = ACTIVATION_SERVER_NAME,
) -> bool:
    """Ask an already running desktop instance to show its window."""
    socket = QLocalSocket()
    socket.connectToServer(server_name)
    if not socket.waitForConnected(timeout_ms):
        return False
    socket.write(b"activate")
    socket.flush()
    socket.waitForBytesWritten(timeout_ms)
    socket.disconnectFromServer()
    return True
