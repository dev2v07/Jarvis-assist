"""Static contract checks for provider activation in the desktop UI."""

from __future__ import annotations

import unittest
from pathlib import Path


class ProviderActivationContractTests(unittest.TestCase):
    FRONTEND_DIR = Path(__file__).resolve().parents[1]
    SOURCE = "\n".join(
        path.read_text(encoding="utf-8")
        for path in sorted(FRONTEND_DIR.rglob("*.py"))
        if "tests" not in path.parts and "__pycache__" not in path.parts
    )

    def _method(self, name: str, next_marker: str) -> str:
        start = self.SOURCE.index(f"def {name}")
        end = self.SOURCE.index(next_marker, start)
        return self.SOURCE[start:end]

    def test_backend_error_detail_reaches_the_ui(self) -> None:
        errors = (
            Path(__file__).resolve().parents[1] / "api_errors.py"
        ).read_text(encoding="utf-8")
        self.assertIn('payload.get("detail")', errors)
        self.assertIn("classify_api_error", errors)
        self.assertIn("failure = classify_api_error(error)", self.SOURCE)
        self.assertIn("self.failed.emit(failure.user_message)", self.SOURCE)

    def test_unimplemented_or_unconfigured_provider_cannot_be_selected(self) -> None:
        reason = self._method("provider_block_reason", "def select_active")
        self.assertIn("implemented", reason)
        self.assertIn("не реализован", reason)
        self.assertIn("не настроен", reason)
        self.assertIn("missing", reason)

        select = self._method("select_active", "def save_state")
        self.assertIn("provider_block_reason(provider_id)", select)
        self.assertIn("return", select)

        toggle = self._method("toggle_provider", "def configure")
        self.assertIn("provider_block_reason(provider_id)", toggle)

    def test_failed_switch_restores_the_backend_state(self) -> None:
        failed = self._method("operation_failed", "def provider_block_reason")
        self.assertIn('provider_state.get("backend_active")', failed)
        self.assertIn("update_card(key)", failed)

        load = self._method("load_data", "def test_all")
        self.assertIn('provider_state["backend_active"] = active["value"]', load)
        self.assertIn('provider_state["backend_enabled"]', load)

    def test_ui_updates_from_backend_and_reports_reachability(self) -> None:
        saved = self._method("saved_state", "def toggle_provider")
        self.assertIn("load_data(data)", saved)
        self.assertIn('"test"', saved)
        self.assertIn("Сервер доступен", saved)
        self.assertIn("Сервер недоступен", saved)

    def test_active_provider_is_read_from_the_backend_response(self) -> None:
        load = self._method("load_data", "def test_all")
        self.assertIn('data.get("provider")', load)
        # Jarvis runs one provider at a time: the card state is derived from the
        # backend's active provider, not unioned with a possibly stale list.
        self.assertIn('enabled.add(active["value"])', load)
        self.assertNotIn("enabled.update(", load)


if __name__ == "__main__":
    unittest.main()
