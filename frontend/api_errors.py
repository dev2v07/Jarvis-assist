"""Classify backend/API failures into safe, user-facing results.

The desktop client talks to the local FastAPI backend with ``requests`` and a
few Qt network calls.  This module is the single place that turns an exception
into:

* ``kind``        - connection / timeout / http / invalid_response / unknown;
* ``status``      - HTTP status when the backend answered;
* ``user_message``- short, secret-free text safe for the UI;
* ``technical``   - sanitized detail for the local trace log only.

It deliberately stays small: no retries, no HTTP client, no Qt imports.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

import requests

__all__ = [
    "ApiFailure",
    "InvalidResponseError",
    "classify_api_error",
    "http_status_message",
    "parse_json_object",
]


class InvalidResponseError(ValueError):
    """Response body was empty, not JSON, or had an unexpected shape."""

    def __init__(self, user_message: str = "", technical: str = "") -> None:
        super().__init__(technical or user_message or "invalid response")
        self.user_message = str(user_message or "")
        self.technical = str(technical or "")


@dataclass(frozen=True)
class ApiFailure:
    kind: str
    status: int | None
    user_message: str
    technical: str


_STATUS_MESSAGES = {
    400: "Backend отклонил запрос",
    401: "Требуется авторизация",
    403: "Доступ запрещён",
    404: "Запрошенные данные не найдены",
    405: "Операция не поддерживается backend",
    409: "Конфликт состояния",
    413: "Запрос слишком большой",
    415: "Backend не принял формат данных",
    422: "Backend отклонил данные запроса",
    429: "Слишком много запросов — повторите позже",
    500: "Внутренняя ошибка backend",
    502: "Backend недоступен (ошибка шлюза)",
    503: "Backend временно недоступен",
    504: "Backend не ответил вовремя",
}

# Query values and bearer tokens must never reach the UI or the trace log.
_SECRET_PATTERNS = (
    re.compile(r"([?&](?:appid|api_key|apikey|key|token|access_token)=)[^&\s]+", re.IGNORECASE),
    re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE),
    re.compile(r"(sk-)[A-Za-z0-9._\-]{8,}"),
)


def _sanitize(text: str, limit: int = 300) -> str:
    value = str(text or "")
    for pattern in _SECRET_PATTERNS:
        value = pattern.sub(r"\1***", value)
    value = " ".join(value.split())
    return value[:limit]


def http_status_message(status: int | None) -> str:
    """Return a short user-facing text for an HTTP status code."""

    if status is None:
        return "Запрос отклонён backend"
    known = _STATUS_MESSAGES.get(status)
    if known:
        return f"{known} (HTTP {status})"
    if 400 <= status < 500:
        return f"Запрос отклонён backend (HTTP {status})"
    if 500 <= status < 600:
        return f"Backend вернул ошибку (HTTP {status})"
    return f"Неожиданный ответ backend (HTTP {status})"


def _payload_detail(payload: object) -> str:
    """Extract a safe ``detail``/``message`` text from a JSON body."""

    if not isinstance(payload, dict):
        return ""
    raw = payload.get("detail") or payload.get("message") or ""
    if isinstance(raw, list):
        parts = []
        for item in raw:
            if isinstance(item, dict):
                parts.append(str(item.get("msg") or item.get("type") or ""))
            else:
                parts.append(str(item))
        raw = "; ".join(part for part in parts if part)
    return _sanitize(str(raw), 240)


def _response_detail(response: object) -> str:
    if response is None:
        return ""
    try:
        payload = response.json()
    except (ValueError, TypeError):
        return ""
    return _payload_detail(payload)


def parse_json_object(response: object, *, operation: str = "") -> dict:
    """Parse a JSON object response or raise InvalidResponseError.

    Empty bodies, non-JSON payloads and unexpected top-level types (lists,
    scalars) are reported as invalid responses instead of leaking a raw
    JSONDecodeError/TypeError into the UI.
    """

    try:
        payload = response.json()
    except ValueError as error:
        raise InvalidResponseError(
            "Backend вернул некорректный ответ.",
            f"{operation or 'request'}: json decode failed ({type(error).__name__})",
        ) from error
    except TypeError as error:  # pragma: no cover - defensive
        raise InvalidResponseError(
            "Backend вернул некорректный ответ.",
            f"{operation or 'request'}: response has no JSON body",
        ) from error
    if not isinstance(payload, dict):
        raise InvalidResponseError(
            "Backend вернул неожиданный ответ.",
            f"{operation or 'request'}: expected JSON object, got {type(payload).__name__}",
        )
    return payload


def classify_api_error(error: BaseException) -> ApiFailure:
    """Map any exception raised by a backend call to a safe ApiFailure."""

    technical = _sanitize(f"{type(error).__name__}: {error}")

    # ConnectTimeout is both Timeout and ConnectionError; an unreachable host
    # is better described as "backend unavailable".
    if isinstance(error, requests.ConnectTimeout):
        return ApiFailure(
            "connection",
            None,
            "Backend недоступен. Проверьте, что Jarvis запущен.",
            technical,
        )
    if isinstance(error, requests.Timeout):
        return ApiFailure(
            "timeout",
            None,
            "Backend не ответил вовремя. Попробуйте ещё раз.",
            technical,
        )
    if isinstance(error, requests.ConnectionError):
        return ApiFailure(
            "connection",
            None,
            "Backend недоступен. Проверьте, что Jarvis запущен.",
            technical,
        )
    if isinstance(error, requests.HTTPError):
        response = getattr(error, "response", None)
        status = getattr(response, "status_code", None)
        detail = _response_detail(response)
        message = http_status_message(status)
        if detail and status not in {401, 403}:
            message = f"{message}: {detail}"
        return ApiFailure("http", status, message[:400], technical)
    if isinstance(error, InvalidResponseError):
        message = error.user_message or "Backend вернул некорректный ответ."
        return ApiFailure(
            "invalid_response",
            None,
            message,
            _sanitize(error.technical or technical),
        )
    if isinstance(error, (json.JSONDecodeError, ValueError)):
        return ApiFailure(
            "invalid_response",
            None,
            "Backend вернул некорректный ответ.",
            technical,
        )
    if isinstance(error, (KeyError, IndexError, TypeError, AttributeError)):
        return ApiFailure(
            "invalid_response",
            None,
            "Backend вернул неожиданный ответ.",
            technical,
        )
    return ApiFailure("unknown", None, "Не удалось выполнить запрос.", technical)
