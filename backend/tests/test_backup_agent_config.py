from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from utils.tooling import backup_data


class BackupAgentConfigTests(unittest.TestCase):
    """Guard settings/secrets inclusion in explicit Jarvis backups."""

    SOURCE = (
        Path(__file__).resolve().parents[2] / "backend" / "agents" / "backup_agent.py"
    ).read_text(encoding="utf-8")

    def test_config_home_is_a_backup_source(self) -> None:
        self.assertIn("CONFIG_HOME", self.SOURCE)
        self.assertIn("str(CONFIG_HOME)", self.SOURCE)

    def test_state_db_stays_in_backup_sources(self) -> None:
        self.assertIn("str(STATE_DB_PATH)", self.SOURCE)

    def test_backup_archive_contains_config_file(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            config = root / "config"
            config.mkdir()
            (config / ".env").write_text("HEL_TEST_SECRET=not-real\n", encoding="utf-8")
            archive = backup_data([str(config)], str(root / "backups"))
            with zipfile.ZipFile(archive) as zf:
                names = zf.namelist()
            self.assertTrue(any(name.endswith("config/.env") for name in names), names)


if __name__ == "__main__":
    unittest.main()
