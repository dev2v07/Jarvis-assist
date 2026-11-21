"""Regression checks for provider status reporting and saved-key fallback.

Covers the FreeLLMAPI integration defects:
* ``/runtime/providers`` must describe the real adapter instead of a fixed stub;
* the old ``HEL_FREELLMAPI_KEY`` name must stay readable;
* an empty settings field must not shadow the key saved in the runtime config.

No real runtime config, model or network service is touched: the runtime config
is patched and HTTP is served by a local stub.
"""

from __future__ import annotations

import asyncio
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from services import config_service, runtime_service
from services.provider_adapters import build_provider_adapter

FREELMAPI_BASE_URL = "http://127.0.0.1:31415/v1"


class _StubHandler(BaseHTTPRequestHandler):
    """Minimal OpenAI-compatible endpoint with optional bearer enforcement."""

    expected_key = ""
    chat_text = "pong"

    def log_message(self, *args):  # keep test output clean
        return

    def _authorized(self) -> bool:
        if not self.expected_key:
            return True
        return self.headers.get("Authorization") == f"Bearer {self.expected_key}"

    def _send(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _unauthorized(self) -> None:
        self._send(
            401,
            {
                "error": {
                    "message": "Invalid API key",
                    "type": "authentication_error",
                }
            },
        )

    def do_GET(self) -> None:  # noqa: N802 - http.server contract
        if not self._authorized():
            self._unauthorized()
            return
        if self.path.rstrip("/").endswith("/models"):
            self._send(200, {"object": "list", "data": [{"id": "auto"}]})
            return
        self._send(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802 - http.server contract
        length = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(length)
        if not self._authorized():
            self._unauthorized()
            return
        if self.path.rstrip("/").endswith("/chat/completions"):
            self._send(
                200,
                {
                    "choices": [
                        {
                            "message": {"content": self.chat_text},
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1},
                },
            )
            return
        self._send(404, {"error": "not found"})


class _StubServer:
    def __init__(self, expected_key: str = "") -> None:
        handler = type(
            "StubHandler",
            (_StubHandler,),
            {"expected_key": expected_key},
        )
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        host, port = self.httpd.server_address[:2]
        self.base_url = f"http://{host}:{port}/v1"

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


def _freellmapi_config(base_url: str = FREELMAPI_BASE_URL, key: str = "saved-key") -> dict[str, str]:
    return {
        "HEL_FREELLMAPI_BASE_URL": base_url,
        "HEL_FREELLMAPI_API_KEY": key,
        "HEL_FREELLMAPI_MODEL": "AUTO",
    }


class FreeLLMAPIAdapterStatusTests(unittest.TestCase):
    def test_without_base_url_is_not_configured(self) -> None:
        adapter = build_provider_adapter(
            "freellmapi",
            {
                "HEL_FREELLMAPI_BASE_URL": "",
                "HEL_FREELLMAPI_API_KEY": "key",
                "HEL_FREELLMAPI_MODEL": "AUTO",
            },
        )

        status = adapter.configuration_status()

        self.assertFalse(status["configured"])
        self.assertIn("HEL_FREELLMAPI_BASE_URL", status["missing"])

    def test_with_base_url_is_configured(self) -> None:
        adapter = build_provider_adapter(
            "freellmapi",
            {
                "HEL_FREELLMAPI_BASE_URL": FREELMAPI_BASE_URL,
                "HEL_FREELLMAPI_API_KEY": "key",
                "HEL_FREELLMAPI_MODEL": "AUTO",
            },
        )

        status = adapter.configuration_status()

        self.assertTrue(status["configured"])
        self.assertEqual(status["missing"], [])
        self.assertTrue(status["implemented"])


class RuntimeProviderSnapshotTests(unittest.TestCase):
    def _snapshot(self, config: dict[str, str], *, probe: bool = False):
        service = runtime_service.ProviderStatusService()
        with patch.object(runtime_service, "read_runtime_config", return_value=dict(config)):
            return service.snapshot(probe=probe)

    @staticmethod
    def _freellmapi_row(snapshot: dict) -> dict:
        return next(
            row for row in snapshot["providers"] if row["provider"] == "freellmapi"
        )

    def test_snapshot_reports_implemented_adapter(self) -> None:
        row = self._freellmapi_row(self._snapshot(_freellmapi_config()))

        self.assertTrue(row["metadata"]["implemented"])
        self.assertTrue(row["metadata"]["configured"])
        self.assertTrue(row["available"])
        self.assertIsNone(row["error"])

    def test_snapshot_accepts_legacy_key_name(self) -> None:
        config = {
            "HEL_FREELLMAPI_BASE_URL": FREELMAPI_BASE_URL,
            "HEL_FREELLMAPI_KEY": "legacy-key",
            "HEL_FREELLMAPI_MODEL": "AUTO",
        }

        row = self._freellmapi_row(self._snapshot(config))

        self.assertTrue(row["metadata"]["configured"])
        self.assertTrue(row["available"])

    def test_snapshot_reports_missing_base_url(self) -> None:
        row = self._freellmapi_row(self._snapshot(_freellmapi_config(base_url="")))

        self.assertFalse(row["available"])
        self.assertEqual(row["error"], "not_configured")
        self.assertIn("HEL_FREELLMAPI_BASE_URL", row["metadata"]["missing"])

    def test_snapshot_does_not_probe_when_disabled(self) -> None:
        with patch.object(runtime_service.requests, "get") as get:
            self._snapshot(_freellmapi_config(), probe=False)

        get.assert_not_called()

    def test_snapshot_reports_authorization_failure(self) -> None:
        server = _StubServer(expected_key="another-key")
        self.addCleanup(server.close)

        row = self._freellmapi_row(
            self._snapshot(_freellmapi_config(base_url=server.base_url), probe=True)
        )

        self.assertFalse(row["available"])
        self.assertEqual(row["error"], "http_401")

    def test_snapshot_reports_unreachable_service(self) -> None:
        row = self._freellmapi_row(
            self._snapshot(_freellmapi_config(base_url="http://127.0.0.1:1/v1"), probe=True)
        )

        self.assertFalse(row["available"])
        self.assertEqual(row["error"], "connection_error")

    def test_snapshot_keeps_provider_contract(self) -> None:
        snapshot = self._snapshot({})

        self.assertEqual(snapshot["schema_version"], 1)
        self.assertEqual(len(snapshot["providers"]), 7)
        self.assertEqual(
            {row["provider"] for row in snapshot["providers"]},
            {
                "stub",
                "ollama",
                "openai",
                "openai_compatible",
                "deepseek",
                "claude",
                "freellmapi",
            },
        )


class SavedKeyFallbackTests(unittest.TestCase):
    def test_empty_payload_key_uses_saved_key(self) -> None:
        server = _StubServer(expected_key="saved-key")
        self.addCleanup(server.close)
        config = _freellmapi_config(base_url=server.base_url, key="saved-key")

        with patch.object(config_service, "read_runtime_config", return_value=dict(config)):
            result = asyncio.run(
                config_service.test_llm_settings(
                    {"provider": "freellmapi", "freellmapi_base_url": server.base_url}
                )
            )

        self.assertTrue(result["ok"], result)

    def test_payload_key_overrides_saved_key(self) -> None:
        server = _StubServer(expected_key="payload-key")
        self.addCleanup(server.close)
        config = _freellmapi_config(base_url=server.base_url, key="saved-key")

        with patch.object(config_service, "read_runtime_config", return_value=dict(config)):
            result = asyncio.run(
                config_service.test_llm_settings(
                    {
                        "provider": "freellmapi",
                        "freellmapi_base_url": server.base_url,
                        "freellmapi_api_key": "payload-key",
                    }
                )
            )

        self.assertTrue(result["ok"], result)

    def test_saved_key_still_fails_on_wrong_credentials(self) -> None:
        server = _StubServer(expected_key="payload-key")
        self.addCleanup(server.close)
        config = _freellmapi_config(base_url=server.base_url, key="saved-key")

        with patch.object(config_service, "read_runtime_config", return_value=dict(config)):
            result = asyncio.run(
                config_service.test_llm_settings(
                    {"provider": "freellmapi", "freellmapi_base_url": server.base_url}
                )
            )

        self.assertFalse(result["ok"])
        self.assertEqual(result["error_code"], "provider_http_error")
        self.assertEqual(result["status_code"], 401)

    def test_deepseek_uses_saved_key(self) -> None:
        server = _StubServer(expected_key="deepseek-saved")
        self.addCleanup(server.close)
        config = {"HEL_DEEPSEEK_API_KEY": "deepseek-saved"}

        with patch.object(config_service, "read_runtime_config", return_value=dict(config)):
            result = asyncio.run(
                config_service.test_llm_settings(
                    {"provider": "deepseek", "deepseek_base_url": server.base_url}
                )
            )

        self.assertTrue(result["ok"], result)

    def test_openai_uses_saved_key(self) -> None:
        server = _StubServer(expected_key="openai-saved")
        self.addCleanup(server.close)
        config = {"HEL_OPENAI_API_KEY": "openai-saved"}

        with patch.object(config_service, "read_runtime_config", return_value=dict(config)):
            result = asyncio.run(
                config_service.test_llm_settings(
                    {"provider": "openai", "openai_base_url": server.base_url}
                )
            )

        self.assertTrue(result["ok"], result)

    def test_all_provider_keys_resolve_from_payload_or_config(self) -> None:
        config = {
            "HEL_CODEX_API_KEY": "codex-saved",
            "HEL_ANTHROPIC_API_KEY": "anthropic-saved",
            "HEL_FREELLMAPI_API_KEY": "freellmapi-saved",
            "HEL_DEEPSEEK_API_KEY": "deepseek-saved",
            "HEL_OPENAI_API_KEY": "openai-saved",
        }
        pairs = (
            ("codex_api_key", "HEL_CODEX_API_KEY", "codex-saved"),
            ("claude_api_key", "HEL_ANTHROPIC_API_KEY", "anthropic-saved"),
            ("freellmapi_api_key", "HEL_FREELLMAPI_API_KEY", "freellmapi-saved"),
            ("deepseek_api_key", "HEL_DEEPSEEK_API_KEY", "deepseek-saved"),
            ("openai_api_key", "HEL_OPENAI_API_KEY", "openai-saved"),
        )

        with patch.object(config_service, "read_runtime_config", return_value=dict(config)):
            for payload_key, env_key, expected in pairs:
                with self.subTest(env_key=env_key):
                    self.assertEqual(
                        config_service._secret_value({}, payload_key, env_key), expected
                    )
                    self.assertEqual(
                        config_service._secret_value(
                            {payload_key: "explicit-new-key"}, payload_key, env_key
                        ),
                        "explicit-new-key",
                    )


if __name__ == "__main__":
    unittest.main()
