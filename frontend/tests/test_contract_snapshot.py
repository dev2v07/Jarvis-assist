"""Frontend contract snapshots: QSettings keys and chat.html window.* API."""

from __future__ import annotations

import ast
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONTRACTS = Path(__file__).resolve().parent / "contracts"
CHAT_HTML = ROOT / "frontend" / "assets" / "CHAT" / "chat.html"


def current_qsettings_keys() -> set[str]:
    keys: set[str] = set()
    for path in (ROOT / "frontend").rglob("*.py"):
        if "__pycache__" in path.parts or "tests" in path.parts:
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="ignore"))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            if node.func.attr not in {"value", "setValue"}:
                continue
            if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                keys.add(node.args[0].value)
    return keys


class QSettingsContractTests(unittest.TestCase):
    def test_existing_keys_are_not_removed(self):
        expected = set(json.loads((CONTRACTS / "qsettings_keys.json").read_text(encoding="utf-8")))
        missing = sorted(expected - current_qsettings_keys())
        self.assertEqual([], missing, f"QSettings keys removed/renamed: {missing}")

    def test_core_keys_exist(self):
        keys = current_qsettings_keys()
        for key in (
            "widget_settings",
            "profile_display_name",
            "chat_system_prompt",
            "voice_model_id",
            "weather_city",
        ):
            self.assertIn(key, keys)


class ChatWindowApiContractTests(unittest.TestCase):
    def test_existing_window_api_is_not_removed(self):
        source = CHAT_HTML.read_text(encoding="utf-8", errors="ignore")
        current = set(re.findall(r"window\.([A-Za-z_][A-Za-z0-9_]*)\s*=", source))
        expected = set(json.loads((CONTRACTS / "chat_window_api.json").read_text(encoding="utf-8")))
        missing = sorted(expected - current)
        self.assertEqual([], missing, f"chat.html window API removed: {missing}")

    def test_critical_window_api_exists(self):
        source = CHAT_HTML.read_text(encoding="utf-8", errors="ignore")
        for name in (
            "loadMessages",
            "appendMessage",
            "updateMessage",
            "removeMessage",
            "completeProcessingMessage",
            "startPolling",
        ):
            self.assertIn(f"window.{name}", source)
        self.assertIn("function updateProcessingMessageInPlace", source)


class ChatBridgeContractTests(unittest.TestCase):
    def test_existing_bridge_slots_are_not_removed(self):
        current: set[str] = set()
        for path in (ROOT / "frontend").rglob("*.py"):
            if "tests" in path.parts or "__pycache__" in path.parts:
                continue
            try:
                tree = ast.parse(path.read_text(encoding="utf-8", errors="ignore"))
            except SyntaxError:
                continue
            for node in tree.body:
                if isinstance(node, ast.ClassDef) and node.name == "JarvisChatBridge":
                    current = {
                        item.name
                        for item in node.body
                        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                        and not item.name.startswith("__")
                    }
        expected = set(json.loads((CONTRACTS / "bridge_slots.json").read_text(encoding="utf-8")))
        self.assertEqual([], sorted(expected - current), "JarvisChatBridge slots removed")

    def test_widget_settings_default_groups(self):
        source = (ROOT / "frontend" / "jarvis_ui.py").read_text(encoding="utf-8", errors="ignore")
        for group in (
            "layers",
            "metrics",
            "actions",
            "targets",
            "motion",
            "datetime",
            "weather",
            "scale_labels",
            "cpu_dots",
            "panel_positions",
        ):
            self.assertIn(f'"{group}"', source)


if __name__ == "__main__":
    unittest.main()
