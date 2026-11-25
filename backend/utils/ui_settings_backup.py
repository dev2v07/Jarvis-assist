"""Export/restore of the desktop UI settings (QSettings) for backups.

The desktop client keeps its UI state (widget calibration, profile, avatar
path, fonts, voice-orb calibration…) in ``HKCU\\Software\\Jarvis``.  It was not
part of any automatic backup, and on 24.11 the key was found empty, losing
the user's calibration.  The export is a JSON snapshot of the key, encrypted
with Windows DPAPI for the current user (it contains profile data).

An isolated profile (``JARVIS_UI_SETTINGS_FILE``) keeps QSettings in an INI
file instead; that file is exported in the same encrypted form.
"""

from __future__ import annotations

import base64
import ctypes
import json
import os
import sys
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

REGISTRY_PATH = r"Software\Jarvis"
EXPORT_NAME = "ui_settings.json.dpapi"


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi(data: bytes, protect: bool) -> bytes:
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    buffer = ctypes.create_string_buffer(data, len(data))
    source = _Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    target = _Blob()
    func = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    ok = func(ctypes.byref(source), None, None, None, None, 0x1, ctypes.byref(target))  # UI_FORBIDDEN
    if not ok:
        raise OSError("DPAPI operation failed")
    try:
        return ctypes.string_at(target.pbData, target.cbData)
    finally:
        kernel32.LocalFree(target.pbData)


def _read_registry_tree(path: str) -> dict:
    import winreg

    def walk(key, sub):
        node = {"values": {}, "keys": {}}
        with winreg.OpenKey(key, sub) as handle:
            index = 0
            while True:
                try:
                    name, value, kind = winreg.EnumValue(handle, index)
                except OSError:
                    break
                if isinstance(value, bytes):
                    value = {"base64": base64.b64encode(value).decode("ascii")}
                node["values"][name] = {"type": kind, "data": value}
                index += 1
            index = 0
            while True:
                try:
                    child = winreg.EnumKey(handle, index)
                except OSError:
                    break
                node["keys"][child] = walk(handle, child)
                index += 1
        return node

    return walk(winreg.HKEY_CURRENT_USER, path)


def snapshot() -> dict | None:
    """Return the UI-settings snapshot, or None when there is nothing to save."""
    ini = str(os.getenv("JARVIS_UI_SETTINGS_FILE", "") or "").strip()
    if ini:
        path = Path(ini)
        if not path.is_file():
            return None
        return {"format": 1, "kind": "ini", "source": path.name,
                "created_at": datetime.now().isoformat(timespec="seconds"),
                "content": path.read_text(encoding="utf-8", errors="replace")}
    if sys.platform != "win32":
        return None
    try:
        tree = _read_registry_tree(REGISTRY_PATH)
    except OSError:
        return None
    return {"format": 1, "kind": "registry", "source": "HKCU\\" + REGISTRY_PATH,
            "created_at": datetime.now().isoformat(timespec="seconds"), "tree": tree}


def export_encrypted() -> bytes | None:
    data = snapshot()
    if data is None or sys.platform != "win32":
        return None
    return _dpapi(json.dumps(data, ensure_ascii=False).encode("utf-8"), protect=True)


def decrypt(blob: bytes) -> dict:
    """Read an exported snapshot (same Windows user only). Restore stays manual."""
    return json.loads(_dpapi(blob, protect=False).decode("utf-8"))
