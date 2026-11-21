"""Unit checks for API failure classification (no Qt, no network)."""

from __future__ import annotations

import json
import unittest

import requests

from frontend.api_errors import (
    InvalidResponseError,
    classify_api_error,
    http_status_message,
    parse_json_object,
)


class _Response:
    def __init__(self, status_code: int, payload=None, json_error: Exception | None = None):
        self.status_code = status_code
        self._payload = payload
        self._json_error = json_error

    def json(self):
        if self._json_error is not None:
            raise self._json_error
        return self._payload


def _http_error(status: int, payload=None, json_error: Exception | None = None) -> requests.HTTPError:
    response = _Response(status, payload, json_error)
    return requests.HTTPError(f"{status} error", response=response)


class HttpResponseClassificationTests(unittest.TestCase):
    STATUS_HINTS = {
        400: "отклонил",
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

    def test_every_status_has_a_safe_message(self) -> None:
        for status, hint in self.STATUS_HINTS.items():
            with self.subTest(status=status):
                failure = classify_api_error(_http_error(status))
                self.assertEqual(failure.kind, "http")
                self.assertEqual(failure.status, status)
                self.assertIn(hint, failure.user_message)
                self.assertNotIn("Traceback", failure.user_message)
                self.assertNotIn("<html", failure.user_message.lower())

    def test_unknown_status_is_handled(self) -> None:
        failure = classify_api_error(_http_error(418))
        self.assertEqual(failure.kind, "http")
        self.assertEqual(failure.status, 418)
        self.assertIn("418", failure.user_message)

    def test_backend_detail_is_kept_when_safe(self) -> None:
        failure = classify_api_error(
            _http_error(400, {"detail": "Unsupported chat mode: GAME. Supported: SELF_LEARNING."})
        )
        self.assertIn("Unsupported chat mode", failure.user_message)

    def test_validation_error_list_is_flattened(self) -> None:
        payload = {"detail": [{"msg": "field required", "loc": ["body", "provider"]}]}
        failure = classify_api_error(_http_error(422, payload))
        self.assertIn("field required", failure.user_message)

    def test_auth_detail_is_not_echoed(self) -> None:
        failure = classify_api_error(_http_error(401, {"detail": "token abcdef expired"}))
        self.assertNotIn("abcdef", failure.user_message)

    def test_non_json_error_body_still_gives_a_message(self) -> None:
        failure = classify_api_error(_http_error(500, json_error=ValueError("html")))
        self.assertEqual(failure.kind, "http")
        self.assertIn("500", failure.user_message)


class TransportClassificationTests(unittest.TestCase):
    def test_connection_refused(self) -> None:
        failure = classify_api_error(requests.ConnectionError("refused"))
        self.assertEqual(failure.kind, "connection")
        self.assertIn("Backend недоступен", failure.user_message)

    def test_connect_timeout_is_connection(self) -> None:
        failure = classify_api_error(requests.ConnectTimeout("connect timeout"))
        self.assertEqual(failure.kind, "connection")

    def test_read_timeout_is_timeout(self) -> None:
        failure = classify_api_error(requests.ReadTimeout("read timeout=6"))
        self.assertEqual(failure.kind, "timeout")
        self.assertIn("не ответил вовремя", failure.user_message)

    def test_unknown_exception(self) -> None:
        failure = classify_api_error(RuntimeError("boom"))
        self.assertEqual(failure.kind, "unknown")
        self.assertIn("Не удалось выполнить запрос", failure.user_message)

    def test_secrets_are_redacted_from_technical_text(self) -> None:
        error = requests.ConnectionError(
            "GET https://api.openweathermap.org/data?q=Paris&appid=SECRETKEY123 "
            "Authorization: Bearer TOPSECRETTOKEN"
        )
        failure = classify_api_error(error)
        self.assertNotIn("SECRETKEY123", failure.technical)
        self.assertNotIn("TOPSECRETTOKEN", failure.technical)
        self.assertIn("***", failure.technical)


class ResponseParsingTests(unittest.TestCase):
    def test_invalid_json(self) -> None:
        response = _Response(200, json_error=json.JSONDecodeError("bad", "", 0))
        with self.assertRaises(InvalidResponseError) as caught:
            parse_json_object(response, operation="load")
        self.assertIn("некорректный", caught.exception.user_message)
        failure = classify_api_error(caught.exception)
        self.assertEqual(failure.kind, "invalid_response")

    def test_empty_body(self) -> None:
        response = _Response(200, json_error=ValueError("Expecting value"))
        with self.assertRaises(InvalidResponseError):
            parse_json_object(response)

    def test_unexpected_structure(self) -> None:
        response = _Response(200, payload=["not", "an", "object"])
        with self.assertRaises(InvalidResponseError) as caught:
            parse_json_object(response, operation="sessions")
        self.assertIn("неожиданный", caught.exception.user_message)

    def test_valid_object(self) -> None:
        self.assertEqual(parse_json_object(_Response(200, payload={"ok": True})), {"ok": True})


class StatusMessageTests(unittest.TestCase):
    def test_known_and_unknown(self) -> None:
        self.assertIn("HTTP 404", http_status_message(404))
        self.assertIn("HTTP 418", http_status_message(418))
        self.assertIn("backend", http_status_message(None).lower())


if __name__ == "__main__":
    unittest.main()
