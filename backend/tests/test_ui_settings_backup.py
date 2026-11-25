"""UI settings (QSettings) are part of the backup, encrypted (24.11 data loss).

Uses an isolated INI profile and a throw-away registry key; the user's real
``HKCU\\Software\\Jarvis`` is never read or written by these tests.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
import uuid
import zipfile
from pathlib import Path
from unittest.mock import patch

from utils.tooling import backup_data, verify_backup


@unittest.skipUnless(sys.platform == "win32", "DPAPI/registry are Windows-only")
class UiSettingsBackupTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self.tmp.name)
        self.ini = self.root / "ui.ini"
        self.ini.write_text("[General]\naccent_color=#123456\nprofile_avatar_path=C:/x.png\n", encoding="utf-8")
        self.env = patch.dict(os.environ, {"JARVIS_UI_SETTINGS_FILE": str(self.ini)})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def _archive(self, include):
        data = self.root / "data.txt"
        data.write_text("x", encoding="utf-8")
        return backup_data([str(data)], str(self.root / "backups"), include)

    def test_backup_contains_encrypted_ui_settings(self):
        from utils.ui_settings_backup import EXPORT_NAME, decrypt

        archive = self._archive(True)
        verify_backup(archive)
        with zipfile.ZipFile(archive) as zf:
            name = next(n for n in zf.namelist() if n.endswith(EXPORT_NAME))
            blob = zf.read(name)
        self.assertNotIn(b"#123456", blob, "settings must not be stored in clear text")
        restored = decrypt(blob)
        self.assertEqual(restored["kind"], "ini")
        self.assertIn("profile_avatar_path", restored["content"])

    def test_plain_backup_call_does_not_touch_ui_settings(self):
        from utils.ui_settings_backup import EXPORT_NAME

        with zipfile.ZipFile(self._archive(False)) as zf:
            self.assertFalse(any(n.endswith(EXPORT_NAME) for n in zf.namelist()))

    def test_registry_tree_snapshot_on_a_temporary_key(self):
        import winreg
        from utils.ui_settings_backup import _read_registry_tree

        path = rf"Software\JarvisBackupTest_{uuid.uuid4().hex}"
        key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, path + r"\Jarvis Assist")
        try:
            winreg.SetValueEx(key, "widget_settings", 0, winreg.REG_SZ, '{"panel_positions": {}}')
            winreg.SetValueEx(key, "window_opacity", 0, winreg.REG_DWORD, 100)
            winreg.SetValueEx(key, "geometry", 0, winreg.REG_BINARY, b"\x01\x02")
            key.Close()
            tree = _read_registry_tree(path)
            values = tree["keys"]["Jarvis Assist"]["values"]
            self.assertEqual(values["window_opacity"]["data"], 100)
            self.assertEqual(values["geometry"]["data"], {"base64": "AQI="})
            self.assertIn("panel_positions", values["widget_settings"]["data"])
        finally:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path + r"\Jarvis Assist")
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)


if __name__ == "__main__":
    unittest.main()
