"""Non-blocking voice status/start client for the desktop shell."""

from __future__ import annotations

import json

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from api_errors import http_status_message
from app.diagnostics import ui_trace


class VoiceStatusClient(QObject):
    """Poll the local voice API without waiting in the GUI event loop."""

    status_received = Signal(dict)
    failed = Signal(str)

    def __init__(self, api_root, parent=None):
        super().__init__(parent)
        self.api_root = api_root
        self.manager = QNetworkAccessManager(self)
        self._status_reply = None
        self._start_reply = None
        self._shutting_down = False

    def poll(self):
        if self._shutting_down or self._status_reply is not None:
            return
        request = QNetworkRequest(QUrl(f"{self.api_root}/voice/status"))
        request.setTransferTimeout(1000)
        reply = self.manager.get(request)
        self._status_reply = reply
        reply.finished.connect(lambda: self._finish_status(reply))

    def _finish_status(self, reply):
        if self._status_reply is reply:
            self._status_reply = None
        try:
            if self._shutting_down:
                return
            if reply.error() != QNetworkReply.NetworkError.NoError:
                self.failed.emit("Backend недоступен. Проверьте, что Jarvis запущен.")
                return
            status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            if status is None:
                self.failed.emit("Backend не ответил вовремя. Попробуйте ещё раз.")
                return
            if not 200 <= int(status) < 300:
                self.failed.emit(http_status_message(int(status)))
                return
            try:
                data = json.loads(bytes(reply.readAll()))
            except ValueError:
                self.failed.emit("Backend вернул некорректный ответ.")
                return
            if not isinstance(data, dict):
                self.failed.emit("Backend вернул неожиданный ответ.")
                return
            self.status_received.emit(data)
        except (ValueError, UnicodeDecodeError) as error:
            self.failed.emit(str(error))
        finally:
            reply.deleteLater()

    def ensure_worker(self, payload):
        if self._shutting_down or self._start_reply is not None:
            return
        request = QNetworkRequest(QUrl(f"{self.api_root}/voice/start"))
        request.setTransferTimeout(2000)
        request.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
        reply = self.manager.post(request, json.dumps(payload).encode("utf-8"))
        self._start_reply = reply
        reply.finished.connect(lambda: self._finish_start(reply))

    def _finish_start(self, reply):
        if self._start_reply is reply:
            self._start_reply = None
        if not self._shutting_down:
            status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            if reply.error() != QNetworkReply.NetworkError.NoError:
                ui_trace("voice.start.failed", status=status, error=reply.errorString())
            elif status is None or not 200 <= int(status) < 300:
                ui_trace("voice.start.failed", status=status, error="http_status")
        reply.deleteLater()

    def shutdown(self):
        self._shutting_down = True
        for reply in (self._status_reply, self._start_reply):
            if reply is not None:
                reply.abort()
