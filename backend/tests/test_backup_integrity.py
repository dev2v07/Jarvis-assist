"""Backup must capture WAL transactions and be verifiable (A24-013, A24-031).

Everything runs in a temporary directory; the user's databases and existing
backups are never opened.
"""

from __future__ import annotations

import os
import sqlite3
import tempfile
import threading
import time
import unittest
import zipfile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from utils.tooling import BACKUP_MANIFEST, backup_data, newest_backup_time, verify_backup


class BackupIntegrityTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self.tmp.name)
        self.db = self.root / "data" / "jarvis_state.sqlite3"
        self.db.parent.mkdir()
        # A live writer that keeps its transactions in -wal (no checkpoint).
        self.writer = sqlite3.connect(self.db)
        self.writer.execute("PRAGMA journal_mode=WAL")
        self.writer.execute("PRAGMA wal_autocheckpoint=0")
        self.writer.execute("CREATE TABLE chat_messages (id TEXT PRIMARY KEY, content TEXT)")
        self.writer.commit()
        for index in range(25):
            self.writer.execute("INSERT INTO chat_messages VALUES (?, ?)", (f"m{index}", "текст"))
        self.writer.commit()
        self.backups = self.root / "backups"

    def tearDown(self):
        self.writer.close()
        self.tmp.cleanup()

    def _restored_count(self, archive):
        with zipfile.ZipFile(archive) as zf:
            name = next(n for n in zf.namelist() if n.endswith("jarvis_state.sqlite3"))
            target = self.root / "restored.sqlite3"
            target.write_bytes(zf.read(name))
        with closing(sqlite3.connect(target)) as conn:
            return conn.execute("SELECT count(*) FROM chat_messages").fetchone()[0]

    def test_wal_transactions_are_in_the_backup(self):
        self.assertTrue(Path(str(self.db) + "-wal").stat().st_size > 0)
        archive = backup_data([str(self.db)], str(self.backups))
        self.assertEqual(self._restored_count(archive), 25)

    def test_archive_has_manifest_and_verifies(self):
        config = self.root / "config"
        config.mkdir()
        (config / ".env").write_text("HEL_TEST=1\n", encoding="utf-8")
        archive = backup_data([str(self.db), str(config)], str(self.backups))
        manifest = verify_backup(archive)
        self.assertIn("data/jarvis_state.sqlite3".split("/")[-1],
                      " ".join(manifest["sqlite_integrity"]))
        self.assertTrue(all(v == "ok" for v in manifest["sqlite_integrity"].values()))
        with zipfile.ZipFile(archive) as zf:
            self.assertIn(BACKUP_MANIFEST, zf.namelist())
            self.assertFalse(any(n.endswith(("-wal", "-shm")) for n in zf.namelist()))

    def test_tampered_archive_is_rejected(self):
        archive = Path(backup_data([str(self.db)], str(self.backups)))
        tampered = self.root / "tampered.zip"
        with zipfile.ZipFile(archive) as src, zipfile.ZipFile(tampered, "w") as dst:
            for item in src.infolist():
                data = src.read(item.filename)
                if item.filename.endswith("jarvis_state.sqlite3"):
                    data = data[:-10] + b"0123456789"
                dst.writestr(item, data)
        with self.assertRaises(RuntimeError):
            verify_backup(tampered)

    def test_no_staging_duplicate_and_existing_backups_untouched(self):
        self.backups.mkdir()
        old = self.backups / "2026-01-01_00-00-00.zip"
        old.write_bytes(b"old")
        old_dir = self.backups / "2026-01-01_00-00-00"
        old_dir.mkdir()
        backup_data([str(self.db)], str(self.backups))
        self.assertEqual(old.read_bytes(), b"old")
        self.assertTrue(old_dir.is_dir())
        leftovers = [p.name for p in self.backups.iterdir() if p.name.startswith(".")]
        self.assertEqual(leftovers, [])

    def test_parallel_runs_produce_distinct_archives(self):
        results = []
        threads = [
            threading.Thread(target=lambda: results.append(backup_data([str(self.db)], str(self.backups))))
            for _ in range(2)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(60)
        self.assertEqual(len(set(results)), 2)
        for archive in results:
            verify_backup(archive)

    def test_failed_backup_leaves_no_partial_archive(self):
        with patch("utils.tooling.verify_backup", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                backup_data([str(self.db)], str(self.backups))
        self.assertEqual(list(self.backups.glob("*.zip")), [])
        self.assertEqual([p for p in self.backups.iterdir()], [])


class BackupScheduleTest(unittest.TestCase):

    def _agent(self, root):
        from agents.backup_agent import BackupAgent
        from core.message_bus import MessageBus

        agent = BackupAgent(MessageBus())
        agent.backup_root = str(root)
        return agent

    def test_overdue_backup_runs_soon_after_startup(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path(tmp) / "2026-01-01_00-00-00.zip"
            old.write_bytes(b"x")
            past = time.time() - 7 * 24 * 3600
            os.utime(old, (past, past))
            agent = self._agent(tmp)
            self.assertLessEqual(agent._seconds_until_due(), agent.STARTUP_GRACE_SECONDS)
            self.assertIsNotNone(newest_backup_time(tmp))

    def test_recent_backup_waits_for_the_remaining_interval(self):
        from config import BACKUP_SCHEDULE_HOURS

        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "2026-01-01_00-00-00.zip").write_bytes(b"x")
            agent = self._agent(tmp)
            delay = agent._seconds_until_due()
            self.assertGreater(delay, BACKUP_SCHEDULE_HOURS * 3600 - 60)

    def test_automatic_backup_is_off_by_default(self):
        """Owner decision 24.11: manual backups only."""
        import asyncio

        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"JARVIS_AUTO_BACKUP": ""}):
            agent = self._agent(tmp)
            asyncio.run(agent.on_start())
            self.assertIsNone(agent._scheduler_task)
            status = agent.status()
            self.assertEqual(status["mode"], "manual")
            self.assertFalse(status["enabled"])

    def test_status_reports_newest_existing_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "2026-01-01_00-00-00.zip").write_bytes(b"x")
            (Path(tmp) / "2026-02-01_00-00-00.zip").write_bytes(b"x")
            self.assertTrue(self._agent(tmp).status()["last_backup"].endswith("2026-02-01_00-00-00.zip"))

    def test_no_backup_yet_runs_after_grace_period(self):
        with tempfile.TemporaryDirectory() as tmp:
            agent = self._agent(tmp)
            self.assertEqual(agent._seconds_until_due(), agent.STARTUP_GRACE_SECONDS)


if __name__ == "__main__":
    unittest.main()
