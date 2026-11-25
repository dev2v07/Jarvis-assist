"""Desktop side of Jarvis editions (Lite / PRO).

The backend (/api/edition) is the source of truth; this module caches its
answer for synchronous UI checks such as "draw a lock on this card".
Unknown state (backend not reachable yet) is treated as unlocked so the UI
never blocks a feature by mistake; the backend still refuses PRO actions
in Lite.
"""

from __future__ import annotations

import threading

import requests

from app.api import API_ROOT

LOCK = "\U0001F512"
UPGRADE_HINT = "Обновить Lite до PRO можно на jarvis-assist.pro."

_state: dict = {}
_lock = threading.Lock()


def fetch_state(timeout: float = 3.0) -> dict:
    """Read /api/edition and cache it.  Returns {} when the backend is down."""
    try:
        response = requests.get(f"{API_ROOT}/api/edition", timeout=timeout)
        data = response.json() if response.ok else {}
    except Exception:
        data = {}
    if isinstance(data, dict) and data:
        set_state(data)
    return dict(data) if isinstance(data, dict) else {}


def set_state(data: dict) -> None:
    global _state
    with _lock:
        _state = dict(data or {})


def state() -> dict:
    with _lock:
        return dict(_state)


def known() -> bool:
    return bool(state())


def is_activated() -> bool:
    current = state()
    return bool(current.get("activated", True)) if current else True


def edition_label() -> str:
    return str(state().get("edition_label") or "")


def version() -> str:
    return str(state().get("version") or "")


def allows(feature: str) -> bool:
    features = state().get("features") or {}
    return bool(features.get(feature, True))


def allows_provider(provider: str) -> bool:
    current = state()
    if not current or current.get("edition") != "lite":
        return True
    # Mirrors backend edition_service.LITE_PROVIDERS (owner decision 2026-11-25).
    return str(provider or "").strip().lower().replace("-", "_") in {
        "ollama", "freellmapi", "openai", "openai_compatible", "deepseek", "nvidia",
    }


def feature_label(feature: str) -> str:
    return str((state().get("pro_features") or {}).get(feature) or "Эта функция")


def pro_text(feature: str) -> str:
    return f"{LOCK} {feature_label(feature)} доступна в Jarvis PRO. {UPGRADE_HINT}"
