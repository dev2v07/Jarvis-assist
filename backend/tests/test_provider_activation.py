"""Regression checks for provider activation (JAR-AI-01).

The backend is the single source of truth for the active provider.  These tests
verify that only implemented and configured providers can be activated, that a
rejected switch writes nothing, and that the settings API and the runtime
provider snapshot stay consistent.

No real runtime config, network call or user setting is touched: the config
store is an in-memory fake and HTTP is mocked.
"""

from __future__ import annotations

import unittest
from unittest.mock import patch

from services import config_service, runtime_service

BASE_CONFIG = {
    "HEL_LLM_PROVIDER": "ollama",
    "HEL_LLM_ENABLED_PROVIDERS": "ollama",
    "HEL_OLLAMA_BASE_URL": "http://127.0.0.1:11434",
    "HEL_OLLAMA_MODEL": "qwen3:8b",
    "HEL_OLLAMA_THINK": "false",
    "HEL_OPENAI_BASE_URL": "https://api.openai.com/v1",
    "HEL_OPENAI_MODEL": "gpt-4o-mini",
    "HEL_DEEPSEEK_BASE_URL": "https://api.deepseek.com",
    "HEL_DEEPSEEK_MODEL": "deepseek-flash",
    "HEL_DEEPSEEK_API_KEY": "deepseek-key",
    "HEL_ANTHROPIC_BASE_URL": "https://api.anthropic.com/v1",
    "HEL_FREELLMAPI_BASE_URL": "http://127.0.0.1:31415/v1",
    "HEL_FREELLMAPI_MODEL": "AUTO",
    "HEL_FREELLMAPI_API_KEY": "free-key",
}


class _ConfigStore:
    """In-memory stand-in for backend/config/.env."""

    def __init__(self, values: dict[str, str] | None = None) -> None:
        self.values = dict(values or BASE_CONFIG)
        self.write_calls: list[dict[str, str]] = []

    def read(self, mask_secrets: bool = True) -> dict[str, str]:
        values = dict(self.values)
        if mask_secrets:
            for key in list(values):
                if any(token in key for token in ("KEY", "TOKEN", "SECRET")):
                    values[key] = "***" if values[key] else ""
        return values

    def update(self, updates: dict[str, str]) -> None:
        self.write_calls.append(dict(updates))
        self.values.update({str(key): str(value) for key, value in updates.items()})


class ProviderActivationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.store = _ConfigStore()
        self._patchers = [
            patch.object(config_service, "read_runtime_config", side_effect=self.store.read),
            patch.object(config_service, "update_runtime_config", side_effect=self.store.update),
            patch.object(config_service.llm_service, "reload_config", lambda: None),
        ]
        for patcher in self._patchers:
            patcher.start()
            self.addCleanup(patcher.stop)

    def _save(self, payload: dict) -> dict:
        return config_service.save_llm_settings(payload)

    def test_activates_configured_provider(self) -> None:
        bundle = self._save(
            {
                "provider": "freellmapi",
                "enabled_providers": ["freellmapi"],
                "freellmapi_base_url": "http://127.0.0.1:31415/v1",
                "freellmapi_model": "AUTO",
            }
        )

        self.assertEqual(bundle["provider"], "freellmapi")
        self.assertEqual(self.store.values["HEL_LLM_PROVIDER"], "freellmapi")
        # Saving one provider must keep the previously enabled providers.
        self.assertEqual(
            set(self.store.values["HEL_LLM_ENABLED_PROVIDERS"].split(",")),
            {"freellmapi", "ollama"},
        )
        self.assertEqual(len(self.store.write_calls), 1)

    def test_rejects_unimplemented_provider(self) -> None:
        with self.assertRaises(ValueError) as caught:
            self._save({"provider": "codex", "enabled_providers": ["codex"]})

        self.assertIn("не реализован", str(caught.exception))
        self.assertEqual(self.store.write_calls, [])
        self.assertEqual(self.store.values["HEL_LLM_PROVIDER"], "ollama")

    def test_rejects_provider_without_api_key(self) -> None:
        with self.assertRaises(ValueError) as caught:
            self._save({"provider": "openai", "enabled_providers": ["openai"]})

        message = str(caught.exception)
        self.assertIn("не настроен", message)
        self.assertIn("HEL_OPENAI_API_KEY", message)
        self.assertEqual(self.store.write_calls, [])
        self.assertEqual(self.store.values["HEL_LLM_PROVIDER"], "ollama")

    def test_rejects_provider_with_invalid_configuration(self) -> None:
        self.store.values["HEL_FREELLMAPI_BASE_URL"] = ""

        with self.assertRaises(ValueError) as caught:
            self._save({"provider": "freellmapi", "enabled_providers": ["freellmapi"]})

        self.assertIn("HEL_FREELLMAPI_BASE_URL", str(caught.exception))
        self.assertEqual(self.store.write_calls, [])

    def test_explicit_key_allows_activation(self) -> None:
        bundle = self._save(
            {
                "provider": "openai",
                "enabled_providers": ["openai"],
                "openai_api_key": "explicit-key",
            }
        )

        self.assertEqual(bundle["provider"], "openai")
        self.assertEqual(self.store.values["HEL_OPENAI_API_KEY"], "explicit-key")

    def test_activation_does_not_probe_the_network(self) -> None:
        with patch("services.provider_adapters.requests.get") as get:
            bundle = self._save({"provider": "ollama", "enabled_providers": ["ollama"]})

        get.assert_not_called()
        self.assertEqual(bundle["provider"], "ollama")

    def test_configured_but_unreachable_provider_stays_activatable(self) -> None:
        """A temporarily stopped server must not block activation."""

        with patch("services.provider_adapters.requests.get", side_effect=OSError("down")), \
                patch("services.provider_adapters.requests.post", side_effect=OSError("down")):
            bundle = self._save({"provider": "ollama", "enabled_providers": ["ollama"]})

        self.assertEqual(bundle["provider"], "ollama")
        self.assertEqual(self.store.values["HEL_LLM_PROVIDER"], "ollama")

    def test_enabled_list_must_contain_the_active_provider(self) -> None:
        with self.assertRaises(ValueError) as caught:
            self._save({"provider": "ollama", "enabled_providers": ["freellmapi"]})

        self.assertIn("входить в список", str(caught.exception))
        self.assertEqual(self.store.write_calls, [])

    def test_failed_activation_keeps_previous_provider_everywhere(self) -> None:
        before_snapshot = self._runtime_snapshot()

        with self.assertRaises(ValueError):
            self._save({"provider": "claude", "enabled_providers": ["claude"]})

        self.assertEqual(self.store.values["HEL_LLM_PROVIDER"], "ollama")
        self.assertEqual(self._runtime_snapshot()["selected_provider"], "ollama")
        self.assertEqual(before_snapshot["selected_provider"], "ollama")

    def test_active_provider_survives_reread_and_matches_runtime(self) -> None:
        self._save(
            {
                "provider": "freellmapi",
                "enabled_providers": ["freellmapi"],
                "freellmapi_base_url": "http://127.0.0.1:31415/v1",
                "freellmapi_model": "AUTO",
            }
        )

        bundle = config_service.get_settings_bundle()
        snapshot = self._runtime_snapshot()

        self.assertEqual(bundle["provider"], "freellmapi")
        self.assertEqual(snapshot["selected_provider"], "freellmapi")
        self.assertEqual(self.store.values["HEL_LLM_PROVIDER"], "freellmapi")
        profile = next(item for item in bundle["profiles"] if item["id"] == "freellmapi")
        self.assertTrue(profile["active"])
        self.assertTrue(profile["status"]["ok"])

    def _runtime_snapshot(self) -> dict:
        with patch.object(runtime_service, "read_runtime_config", side_effect=self.store.read):
            return runtime_service.ProviderStatusService().snapshot(probe=False)


if __name__ == "__main__":
    unittest.main()
