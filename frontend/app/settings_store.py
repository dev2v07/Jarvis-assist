"""Where the desktop client keeps its QSettings."""

from __future__ import annotations

import os

from PySide6.QtCore import QSettings


def open_ui_settings() -> QSettings:
    """Return the UI settings store.

    Normally ``HKCU\Software\Jarvis\Jarvis Assist``.  ``JARVIS_UI_SETTINGS_FILE``
    points an isolated profile (acceptance runs, tests) at an INI file so it
    never reads or writes the user's real settings.
    """
    path = str(os.getenv("JARVIS_UI_SETTINGS_FILE", "") or "").strip()
    if path:
        return QSettings(path, QSettings.Format.IniFormat)
    return QSettings("Jarvis", "Jarvis Assist")
