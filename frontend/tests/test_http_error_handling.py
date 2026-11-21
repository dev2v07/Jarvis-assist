"""HTTP error, timeout and response-shape handling in the Qt network bridge.

The worker is exercised directly (no event loop spin needed for direct signal
connections); responses are fakes, so no backend or external service is used.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from unittest.mock import patch

import requests
from PySide6.QtWidgets import QApplication

from frontend.jarvis_ui import NetworkOperationWorker

FRONTEND_DIR = Path(__file__).resolve().parents[1]
SOURCE = "\n".join(
    path.read_text(encoding="utf-8")
    for path in sorted(FRONTEND_DIR.rglob("*.py"))
    if "tests" not in path.parts and "__pycache__" not in path.parts
)


class _FakeResponse:
    def __init__(self, status_code: int = 200, payload=None, json_exc: Exception | None = None):
        self.status_code = status_code
        self._payload = payload
        self._json_exc = json_exc

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} error", response=self)

    def json(self):
        if self._json_exc is not None:
            raise self._json_exc
        return self._payload


def _run_worker(operation: str = "load", *, payload=None, params=None) -> dict:
    worker = NetworkOperationWorker(operation, payload=payload, params=params)
    result: dict = {"data": None, "error": None, "completed": False}
    worker.finished.connect(lambda data: result.__setitem__("data", data))
    worker.failed.connect(lambda error: result.__setitem__("error", error))
    worker.completed.connect(lambda: result.__setitem__("completed", True))
    worker.run()
    return result


class HttpStatusHandlingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    HINTS = {
        400: "отклонил запрос",
        401: "авторизация",
        403: "запрещён",
        404: "не найдены",
        409: "Конфликт",
        422: "отклонил данные",
        429: "Слишком много",
        500: "Внутренняя ошибка",
        502: "шлюза",
        503: "временно недоступен",
        504: "не ответил вовремя",
    }

    def test_every_status_is_user_readable(self) -> None:
        for status, hint in self.HINTS.items():
            with self.subTest(status=status):
                with patch(
                    "app.network.requests.get",
                    return_value=_FakeResponse(status, {"detail": "oops"}),
                ):
                    result = _run_worker("load")
                self.assertIsNone(result["data"])
                self.assertIsNotNone(result["error"])
                self.assertIn(hint, result["error"])
                self.assertTrue(result["completed"])

    def test_backend_detail_is_kept(self) -> None:
        with patch(
            "app.network.requests.get",
            return_value=_FakeResponse(400, {"detail": "Unsupported chat mode: GAME."}),
        ):
            result = _run_worker("load")

        self.assertIn("Unsupported chat mode: GAME.", result["error"])

    def test_validation_error_is_flattened(self) -> None:
        payload = {"detail": [{"msg": "field required", "loc": ["body", "provider"]}]}
        with patch(
            "app.network.requests.get",
            return_value=_FakeResponse(422, payload),
        ):
            result = _run_worker("load")

        self.assertIn("field required", result["error"])


class TransportHandlingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_backend_not_running(self) -> None:
        with patch(
            "app.network.requests.get",
            side_effect=requests.ConnectionError("refused"),
        ):
            result = _run_worker("load")

        self.assertIn("Backend недоступен", result["error"])
        self.assertNotIn("HTTPConnectionPool", result["error"])
        self.assertTrue(result["completed"])

    def test_timeout(self) -> None:
        with patch(
            "app.network.requests.get",
            side_effect=requests.ReadTimeout("read timeout=6"),
        ):
            result = _run_worker("load")

        self.assertIn("не ответил вовремя", result["error"])
        self.assertIsNone(result["data"])

    def test_success_after_failure(self) -> None:
        failure = requests.ConnectionError("refused")
        with patch(
            "app.network.requests.get",
            side_effect=[failure, _FakeResponse(200, {"provider": "ollama"})],
        ):
            first = _run_worker("load")
            second = _run_worker("load")

        self.assertIsNotNone(first["error"])
        self.assertEqual(second["data"], {"provider": "ollama"})
        self.assertIsNone(second["error"])


class ResponseShapeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_invalid_json(self) -> None:
        fake = _FakeResponse(200, json_exc=json.JSONDecodeError("bad", "", 0))
        with patch("app.network.requests.get", return_value=fake):
            result = _run_worker("load")

        self.assertIn("некорректный ответ", result["error"])
        self.assertIsNone(result["data"])

    def test_empty_body(self) -> None:
        fake = _FakeResponse(200, json_exc=ValueError("Expecting value"))
        with patch("app.network.requests.get", return_value=fake):
            result = _run_worker("load")

        self.assertIn("некорректный ответ", result["error"])

    def test_unexpected_top_level_type(self) -> None:
        with patch("app.network.requests.get", return_value=_FakeResponse(200, [])):
            result = _run_worker("sessions")

        self.assertIn("неожиданный ответ", result["error"])
        self.assertIsNone(result["data"])

    def test_valid_object_is_delivered(self) -> None:
        with patch(
            "app.network.requests.get",
            return_value=_FakeResponse(200, {"provider": "ollama", "profiles": []}),
        ):
            result = _run_worker("load")

        self.assertEqual(result["data"], {"provider": "ollama", "profiles": []})
        self.assertIsNone(result["error"])


class ErrorTraceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_trace_records_kind_and_redacts_secrets(self) -> None:
        calls = []
        error = requests.ConnectionError(
            "GET http://127.0.0.1:8000/x?appid=SECRETKEY Bearer TOPSECRET"
        )
        with patch("app.network.requests.get", side_effect=error), \
                patch("app.network._ui_trace", side_effect=lambda *a, **k: calls.append((a, k))):
            _run_worker("load")

        failure_events = [kwargs for _args, kwargs in calls if kwargs.get("kind")]
        self.assertTrue(failure_events)
        event = failure_events[-1]
        self.assertEqual(event["kind"], "connection")
        self.assertNotIn("SECRETKEY", event["technical"])
        self.assertNotIn("TOPSECRET", event["technical"])


class UiContractTests(unittest.TestCase):
    def test_worker_emits_the_classified_message(self) -> None:
        self.assertIn("failure = classify_api_error(error)", SOURCE)
        self.assertIn("self.failed.emit(failure.user_message)", SOURCE)

    def test_bridge_always_completes_even_on_failure(self) -> None:
        start = SOURCE.index("class NetworkOperationBridge")
        end = SOURCE.index("def start_network_operation", start)
        bridge = SOURCE[start:end]
        self.assertIn("def _complete(self)", bridge)
        self.assertIn("self.completed.emit()", bridge)
        self.assertIn("finally:", bridge)

    def test_provider_dialog_keeps_user_input_on_error(self) -> None:
        start = SOURCE.index("def _run_provider_operation")
        end = SOURCE.index("def load_current", start)
        method = SOURCE[start:end]
        self.assertIn("self.status.setText", method)
        self.assertNotIn("self.key.clear()", method)
        self.assertNotIn("self.base.clear()", method)

    def test_failed_save_is_not_marked_as_saved(self) -> None:
        start = SOURCE.index("def operation_failed")
        end = SOURCE.index("def provider_block_reason", start)
        method = SOURCE[start:end]
        self.assertIn('mark_saved("RETRY")', method)
        self.assertNotIn('mark_saved("SAVED")', method)


if __name__ == "__main__":
    unittest.main()
