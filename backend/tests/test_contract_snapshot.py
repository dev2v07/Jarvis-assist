"""Contract snapshots: API routes, chat SQLite schema, canonical storage paths.

These tests protect compatibility during the JAR-ARCH-02 strangler migration:
routes/tables/columns/keys may be added, but existing contracts must not be
removed or renamed without an explicit compatibility decision.
"""

from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

CONTRACTS = Path(__file__).resolve().parent / "contracts"


class ApiRouteContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        import main  # noqa: PLC0415 - backend composition root

        routes = set()
        for route in main.app.routes:
            path = str(getattr(route, "path", "") or "")
            if not path or path.startswith(("/openapi", "/docs", "/redoc")):
                continue
            methods = getattr(route, "methods", None)
            if methods:
                for method in methods:
                    if method not in {"HEAD", "OPTIONS"}:
                        routes.add(f"{method} {path}")
            else:
                routes.add(f"WEBSOCKET {path}")
        cls.routes = routes

    def test_existing_routes_are_still_registered(self):
        expected = set(json.loads((CONTRACTS / "api_routes.json").read_text(encoding="utf-8")))
        missing = sorted(expected - self.routes)
        self.assertEqual([], missing, f"routes removed or renamed: {missing}")

    def test_chat_route_contract(self):
        self.assertIn("POST /chat", self.routes)
        self.assertIn("POST /chat/cancel/{turn_id}", self.routes)
        self.assertIn("GET /chat/sessions", self.routes)
        self.assertIn("GET /runtime/events", self.routes)

    def test_voice_route_contract(self):
        for route in (
            "POST /voice/start",
            "POST /voice/stop",
            "GET /voice/status",
            "POST /voice/microphone",
            "POST /voice/session/start",
            "POST /voice/session/stop",
        ):
            self.assertIn(route, self.routes)


class ChatSchemaContractTests(unittest.TestCase):
    def test_existing_tables_and_columns_are_present(self):
        from services.chat_store import ChatStore

        expected = json.loads((CONTRACTS / "chat_schema.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as directory:
            store = ChatStore(Path(directory) / "state.sqlite3")
            connection = sqlite3.connect(store.db_path)
            try:
                tables = {
                    row[0]
                    for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    )
                    if not row[0].startswith("sqlite_")
                }
                for table, columns in expected.items():
                    self.assertIn(table, tables)
                    actual = [row[1] for row in connection.execute(f"PRAGMA table_info({table})")]
                    for column in columns:
                        self.assertIn(column, actual, f"{table}.{column} removed")
            finally:
                connection.close()


class StoragePathContractTests(unittest.TestCase):
    def test_canonical_relative_paths(self):
        from services.storage_registry import StoragePaths

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            paths = StoragePaths.from_backend_root(root)
            self.assertEqual(Path("data/jarvis_state.sqlite3"), paths.chat_state.relative_to(root))
            self.assertEqual(Path("data/jarvis.sqlite3"), paths.request_history.relative_to(root))
            self.assertEqual(
                Path("data/account_system/account_state.sqlite3"),
                paths.account_state.relative_to(root),
            )
            self.assertEqual(root.parent / "data" / "filesystem_index.db", paths.filesystem_index)


if __name__ == "__main__":
    unittest.main()
