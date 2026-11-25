"""Tiny in-process event bus: backend command services -> desktop UI (polled)."""

from __future__ import annotations

import threading
import time

_LOCK = threading.Lock()
_EVENTS: list[dict] = []


def publish(kind: str, **data) -> None:
    with _LOCK:
        _EVENTS.append({"kind": kind, "at": time.time(), **data})
        del _EVENTS[:-100]


def since(timestamp: float) -> list[dict]:
    with _LOCK:
        return [event for event in _EVENTS if event["at"] > timestamp]
