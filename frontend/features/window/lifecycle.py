"""Window shutdown and system-tray lifecycle."""

from __future__ import annotations

import requests
from PySide6.QtWidgets import QApplication, QWidget

from app.api import API_ROOT
from app.diagnostics import ui_trace as _ui_trace


class WindowLifecycleMixin:
    """Tray/exit behavior mixed into JarvisUI."""

    def _shutdown_application(self, event):
        """Existing full-shutdown path, used by the tray Exit action."""
        if getattr(self, "_shutdown_started", False):
            event.accept()
            return
        self._force_exit = True
        game_window = getattr(self, "game_window", None)
        if game_window is not None:
            self._save_game_window_geometry()
            game_window.close()
        self.voice_status_timer.stop()
        self.voice_status_client.shutdown()
        self.weather_timer.stop()
        self._stop_runtime_delta_worker()
        if self._network_jobs:
            # Let bounded HTTP workers deliver their queued result while the
            # event loop is alive instead of destroying a live bridge.
            self._closing_after_jobs = True
            _ui_trace("window.close.deferred", active_jobs=len(self._network_jobs))
            event.ignore()
            self.hide()
            return
        self._shutdown_started = True
        _ui_trace("window.close.accepted")
        tray = getattr(self, "_tray_manager", None)
        if tray is not None:
            tray.shutdown()
        QApplication.instance().removeEventFilter(self)
        worker = getattr(self, "_dictation_worker", None)
        thread = getattr(self, "_dictation_thread", None)
        if worker and thread and thread.isRunning():
            worker.request_cancel()
            thread.quit()
            thread.wait(1500)
        if hasattr(self, "status_widget"):
            self.status_widget.close()
        try:
            requests.post(f"{API_ROOT}/voice/stop", timeout=2)
        except requests.RequestException as error:
            _ui_trace("shutdown.voice_stop.failed", kind=type(error).__name__)
        QWidget.closeEvent(self, event)
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def _quit_from_tray(self):
        """Explicit full exit from the tray menu."""
        self._force_exit = True
        self.close()

    def attach_tray(self, tray_manager):
        """Attach the separately owned tray component to this window."""
        self._tray_manager = tray_manager
        tray_manager.exit_requested.connect(self._quit_from_tray)
