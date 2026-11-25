"""The user's optional home address, used as the default start of map routes.

Stored only locally in ``<CONFIG_HOME>/location.json``; never logged.  Empty
means "not set": routes then start from the city in the weather settings.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path

_LOCK = threading.Lock()


def _path() -> Path:
    try:
        from config import CONFIG_HOME

        return Path(CONFIG_HOME) / "location.json"
    except Exception:
        return Path.home() / ".jarvis" / "location.json"


def get_home_address(path: Path | None = None) -> str:
    try:
        data = json.loads((path or _path()).read_text(encoding="utf-8"))
        return str(data.get("home_address") or "").strip()
    except (OSError, ValueError, AttributeError):
        return ""


def set_home_address(address: str, path: Path | None = None) -> str:
    address = " ".join(str(address or "").split())[:200]
    target = path or _path()
    with _LOCK:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".tmp")
        tmp.write_text(json.dumps({"version": 1, "home_address": address}, ensure_ascii=False), encoding="utf-8")
        tmp.replace(target)
    return address
