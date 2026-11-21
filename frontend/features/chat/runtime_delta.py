"""Background reader for bounded runtime deltas of one chat turn."""

from __future__ import annotations

import time
import threading

import requests
from PySide6.QtCore import QObject, Signal, Slot

from app.diagnostics import ui_trace


class RuntimeDeltaWorker(QObject):
    """Read bounded runtime deltas without putting polling on the GUI thread."""

    delta = Signal(str)
    stage = Signal(str)
    finished = Signal()

    def __init__(self, turn_id: str, api_root: str):
        super().__init__()
        self.turn_id = str(turn_id)
        self.api_root = str(api_root).rstrip("/")
        self._stop_event = threading.Event()

    def request_stop(self):
        self._stop_event.set()

    @Slot()
    def run(self):
        seen: set[str] = set()
        last_emit = 0.0
        accumulated = ""
        failure_logged = False
        try:
            while not self._stop_event.is_set():
                try:
                    response = requests.get(
                        f"{self.api_root}/runtime/events",
                        params={"turn_id": self.turn_id, "limit": 256},
                        timeout=0.7,
                    )
                    response.raise_for_status()
                    payload = response.json()
                    if not isinstance(payload, dict):
                        raise TypeError("runtime events response is not an object")
                    events = payload.get("events") or []
                    if not isinstance(events, list):
                        events = []
                    failure_logged = False
                except (requests.RequestException, ValueError, TypeError, AttributeError):
                    # This poll runs several times per second; keep one bounded
                    # diagnostic entry per outage instead of flooding the log.
                    if not failure_logged:
                        failure_logged = True
                        ui_trace("runtime_delta.unavailable")
                    events = []
                for event in events:
                    event_id = str(event.get("event_id") or "")
                    if event_id and event_id in seen:
                        continue
                    if event_id:
                        seen.add(event_id)
                    event_type = str(event.get("event_type") or "")
                    payload = event.get("payload") or {}
                    stage_text = {
                        "plan.created": f"План создан: {payload.get('step_count', 0)} шагов",
                        "item.started": "Анализирую запрос…",
                        "tool.selected": f"Инструмент: {payload.get('agent') or payload.get('route') or 'определяется'}",
                        "step_started": f"Выполняю шаг {payload.get('index', '')}/{payload.get('total', '')}".strip("/"),
                        "step.verified": "Шаг проверен",
                        "step.verification_failed": "Шаг завершён с предупреждением",
                        "task.completed": "Задача выполнена",
                    }.get(event_type)
                    if stage_text:
                        self.stage.emit(stage_text)
                    if event_type == "message.delta":
                        accumulated = str(payload.get("accumulated") or accumulated)
                        now = time.monotonic()
                        if now - last_emit >= 0.06:
                            self.delta.emit(accumulated)
                            last_emit = now
                    if event_type in {"turn.completed", "turn.aborted", "turn.failed"}:
                        if accumulated:
                            self.delta.emit(accumulated)
                        return
                time.sleep(0.08)
        finally:
            self.finished.emit()
