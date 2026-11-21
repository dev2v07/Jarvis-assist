"""Opt-in UI diagnostics; must never interfere with the GUI thread."""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime


def ui_trace(stage, **fields):
    """Write one JSON trace record when JARVIS_UI_TRACE is enabled."""
    if os.getenv("JARVIS_UI_TRACE", "").lower() not in {"1", "true", "yes", "on"}:
        return
    try:
        trace_path = os.getenv(
            "JARVIS_UI_TRACE_PATH",
            os.path.join(os.environ.get("TEMP", os.getcwd()), "jarvis-ui-trace.log"),
        )
        payload = {
            "time": datetime.now().isoformat(timespec="milliseconds"),
            "pid": os.getpid(),
            "thread": threading.current_thread().name,
            "stage": stage,
            **fields,
        }
        with open(trace_path, "a", encoding="utf-8") as trace_file:
            trace_file.write(json.dumps(payload, ensure_ascii=False, default=str) + "\n")
    except Exception:
        return
