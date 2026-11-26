"""Read a setting from the process environment or the saved runtime config.

Switches saved from the Settings window go to the runtime config file
(``config.update_runtime_config``); a freshly started backend does not have
them in ``os.environ``.  Reading only ``os.getenv`` silently ignored them
(GigaAM stayed off after the owner enabled it, 2026-11-26).
"""

from __future__ import annotations

import os
import time

_CACHE: dict = {"at": 0.0, "values": {}}


def setting(key: str, default: str = "") -> str:
    value = os.getenv(key)
    if value is not None and str(value).strip():
        return str(value).strip()
    now = time.monotonic()
    if now - _CACHE["at"] > 3.0:  # the file can change from the Settings window
        try:
            from config import read_runtime_config

            _CACHE["values"] = read_runtime_config(mask_secrets=True)
        except Exception:  # noqa: BLE001 - legacy scripts without config
            _CACHE["values"] = {}
        _CACHE["at"] = now
    return str(_CACHE["values"].get(key) or default).strip()
