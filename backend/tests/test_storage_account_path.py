"""Account/backend root single-source-of-truth tests."""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services import storage_registry


class BackendRootResolverTests(unittest.TestCase):
    def test_frozen_gui_and_backend_resolve_the_same_internal_root(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            app = Path(directory) / "JarvisAssistant"
            internal = app / "backend_runtime" / "_internal"
            (internal / "voice_engine").mkdir(parents=True)
            (internal / "data").mkdir()
            (internal / "config").mkdir()
            backend_exe = app / "JarvisAssistant.exe"
            with patch.object(storage_registry.sys, "frozen", True, create=True), patch.object(
                storage_registry.sys, "executable", str(backend_exe)
            ), patch.dict(storage_registry.os.environ, {"JARVIS_BACKEND_ROOT": ""}):
                gui_root = storage_registry.resolve_backend_root()
            with patch.object(storage_registry.sys, "frozen", True, create=True), patch.object(
                storage_registry.sys, "executable", str(app / "backend_runtime" / "JarvisBackend.exe")
            ), patch.dict(storage_registry.os.environ, {"JARVIS_BACKEND_ROOT": ""}):
                backend_root = storage_registry.resolve_backend_root()
            self.assertEqual(internal.resolve(), gui_root.resolve())
            self.assertEqual(internal.resolve(), backend_root.resolve())

    def test_source_root_is_backend_checkout(self) -> None:
        with patch.object(storage_registry.sys, "frozen", False, create=True), patch.dict(
            storage_registry.os.environ, {"JARVIS_BACKEND_ROOT": ""}
        ):
            root = storage_registry.resolve_backend_root()
        self.assertEqual(Path(storage_registry.__file__).resolve().parents[1], root)

    def test_frozen_storage_paths_use_local_appdata_data_home(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(storage_registry.sys, "frozen", True, create=True), patch.dict(
                storage_registry.os.environ,
                {"JARVIS_DATA_HOME": "", "LOCALAPPDATA": directory},
            ):
                paths = storage_registry.resolve_storage_paths(Path(directory) / "app")
            data_home = (Path(directory) / "Jarvis Assistant" / "data").resolve()
            self.assertEqual(data_home / "jarvis_state.sqlite3", paths.chat_state)
            self.assertEqual(data_home / "account_system" / "account_state.sqlite3", paths.account_state)
            self.assertEqual(data_home / "filesystem_index.db", paths.filesystem_index)

    def test_source_storage_paths_keep_backend_layout(self) -> None:
        with patch.object(storage_registry.sys, "frozen", False, create=True), patch.dict(
            storage_registry.os.environ, {"JARVIS_DATA_HOME": ""}
        ):
            root = storage_registry.resolve_backend_root()
            paths = storage_registry.resolve_storage_paths(root)
        self.assertEqual(root / "data" / "jarvis_state.sqlite3", paths.chat_state)


class AccountMigrationTests(unittest.TestCase):
    def test_legacy_database_is_copied_once_with_backup(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            legacy = root / "legacy" / "account_state.sqlite3"
            legacy.parent.mkdir()
            connection = sqlite3.connect(legacy)
            connection.execute("CREATE TABLE account_schema (id INTEGER PRIMARY KEY, version INTEGER)")
            connection.execute("INSERT INTO account_schema VALUES (1, 1)")
            connection.commit()
            connection.close()
            canonical = root / "canonical"

            migrated = storage_registry.migrate_legacy_account_state(canonical, [legacy])
            self.assertEqual(legacy, migrated)
            target = canonical / "account_state.sqlite3"
            self.assertTrue(target.is_file())
            check = sqlite3.connect(target)
            try:
                self.assertEqual(1, check.execute("SELECT version FROM account_schema").fetchone()[0])
            finally:
                check.close()
            backups = list((canonical / "backups").glob("account_state-pre-canonical-*.sqlite3"))
            self.assertEqual(1, len(backups))

            second = root / "second.sqlite3"
            second.write_bytes(b"not a database")
            self.assertIsNone(storage_registry.migrate_legacy_account_state(canonical, [second]))
            self.assertEqual(legacy.read_bytes(), target.read_bytes())

    def test_runtime_data_migrates_once_without_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            legacy = root / "legacy"
            legacy.mkdir()
            source = legacy / "jarvis_state.sqlite3"
            connection = sqlite3.connect(source)
            connection.execute("CREATE TABLE marker (value TEXT)")
            connection.execute("INSERT INTO marker VALUES ('legacy')")
            connection.commit()
            connection.close()
            target = root / "home"
            migrated = storage_registry.migrate_runtime_data(target, [legacy])
            self.assertIn("jarvis_state.sqlite3", migrated)
            check = sqlite3.connect(target / "jarvis_state.sqlite3")
            try:
                self.assertEqual("legacy", check.execute("SELECT value FROM marker").fetchone()[0])
            finally:
                check.close()
            second = root / "second"
            second.mkdir()
            (second / "jarvis_state.sqlite3").write_bytes(b"not sqlite")
            self.assertNotIn("jarvis_state.sqlite3", storage_registry.migrate_runtime_data(target, [second]))

    def test_ui_uses_the_shared_resolver(self) -> None:
        source = (Path(__file__).resolve().parents[2] / "frontend" / "jarvis_ui.py").read_text(
            encoding="utf-8", errors="ignore"
        )
        self.assertIn("resolve_storage_paths()", source)
        self.assertIn("migrate_legacy_account_state(", source)


if __name__ == "__main__":
    unittest.main()
