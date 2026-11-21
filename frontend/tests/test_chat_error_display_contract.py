"""Static contract checks for chat error reporting in the desktop UI."""

from __future__ import annotations

import unittest
from pathlib import Path


class ChatErrorDisplayContractTests(unittest.TestCase):
    FRONTEND_DIR = Path(__file__).resolve().parents[1]
    SOURCE = (
        (FRONTEND_DIR / "jarvis_ui.py").read_text(encoding="utf-8")
        + "\n"
        + (FRONTEND_DIR / "features" / "chat" / "controller.py").read_text(encoding="utf-8")
        + (FRONTEND_DIR / "app" / "network.py").read_text(encoding="utf-8")
    )

    def _function(self, name: str, next_marker: str) -> str:
        start = self.SOURCE.index(f"def {name}")
        end = self.SOURCE.index(next_marker, start)
        return self.SOURCE[start:end]

    def test_backend_detail_list_is_flattened(self) -> None:
        errors = (
            Path(__file__).resolve().parents[1] / "api_errors.py"
        ).read_text(encoding="utf-8")
        self.assertIn("isinstance(raw, list)", errors)
        self.assertIn('item.get("msg")', errors)
        self.assertIn("message[:400]", errors)
        self.assertIn("failure = classify_api_error(error)", self.SOURCE)

    def test_chat_failure_shows_the_backend_reason(self) -> None:
        body = self._function("_chat_request_failed", "def _chat_request_done")
        self.assertIn("Ошибка ответа:", body)
        self.assertIn("Ошибка соединения", body)
        self.assertEqual(body.count("self.add_message("), 1)
        self.assertIn("_stop_runtime_delta_worker()", body)

    def test_chat_failure_keeps_single_error_bubble(self) -> None:
        body = self._function("_chat_request_failed", "def _chat_request_done")
        # The failed processing bubble is removed before the error bubble is
        # added, so a failed turn leaves exactly one message in the chat.
        self.assertIn("window.removeMessage", body)
        self.assertLess(body.index("window.removeMessage"), body.index("self.add_message("))


if __name__ == "__main__":
    unittest.main()
