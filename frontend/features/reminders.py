"""Desktop notifications for due reminders (backend: GET /reminders/fired).

Polls every 15 s in a Python thread (never blocks the GUI) and shows a tray
balloon on the GUI thread through a queued signal.
"""

from __future__ import annotations

import threading
import time

import requests
from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QSystemTrayIcon

from app.api import API_ROOT


class ReminderNotifier(QObject):
    """Reminders (tray balloons) and backend UI events (e.g. GAME MODE)."""

    fired = Signal(list)
    ui_events = Signal(list)

    def __init__(self, tray_manager, interval_ms: int = 3000, parent=None):
        super().__init__(parent)
        self.tray_manager = tray_manager
        self.window = parent
        self._since = time.time() - 60  # show reminders that fired just before UI start
        self._events_since = time.time()
        self._busy = False
        self.fired.connect(self._show)
        self.ui_events.connect(self._apply_ui_events)
        self.timer = QTimer(self)
        self.timer.setInterval(interval_ms)
        self.timer.timeout.connect(self._poll)

    def start(self):
        self.timer.start()
        QTimer.singleShot(3000, self._poll)

    def _poll(self):
        if self._busy:
            return
        self._busy = True

        def worker():
            try:
                response = requests.get(f"{API_ROOT}/reminders/fired", params={"since": self._since}, timeout=4)
                data = response.json() if response.ok else {}
                items = data.get("fired") or []
                if items:
                    self._since = max(float(item.get("at", 0)) for item in items)
                    self.fired.emit(items)
                response = requests.get(f"{API_ROOT}/ui/events", params={"since": self._events_since}, timeout=4)
                events = (response.json() if response.ok else {}).get("events") or []
                if events:
                    self._events_since = max(float(item.get("at", 0)) for item in events)
                    self.ui_events.emit(events)
            except Exception:
                pass
            finally:
                self._busy = False

        threading.Thread(target=worker, name="jarvis-reminder-poll", daemon=True).start()

    def _apply_ui_events(self, events):
        window = self.window
        for event in events:
            if event.get("kind") == "game_mode" and window is not None:
                try:
                    if event.get("enabled") and hasattr(window, "enter_game_mode"):
                        window.enter_game_mode()
                    elif not event.get("enabled") and hasattr(window, "exit_game_mode"):
                        window.exit_game_mode()
                except Exception:
                    pass

    def _show(self, items):
        tray = getattr(self.tray_manager, "tray_icon", None)
        for item in items:
            text = str(item.get("text") or "")
            if tray is not None:
                tray.showMessage("Jarvis — напоминание", text, QSystemTrayIcon.MessageIcon.Information, 15000)
