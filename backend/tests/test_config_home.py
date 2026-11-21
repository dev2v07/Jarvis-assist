"""Regression tests for the stable CONFIG_HOME and provider merge rules."""

from __future__ import annotations

import asyncio
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import config
from services import config_service


class ConfigHomeTests(unittest.TestCase):
    def test_explicit_override_wins(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {"JARVIS_CONFIG_HOME": directory}):
                self.assertEqual(Path(directory), config.resolve_config_home())

    def test_source_uses_backend_config(self) -> None:
        with patch.dict(os.environ, {"JARVIS_CONFIG_HOME": ""}), patch.object(
            config.sys, "frozen", False, create=True
        ):
            self.assertEqual(config.BASE_DIR / "config", config.resolve_config_home())

    def test_frozen_uses_local_appdata(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(
                os.environ,
                {"JARVIS_CONFIG_HOME": "", "LOCALAPPDATA": directory},
            ), patch.object(config.sys, "frozen", True, create=True):
                expected = Path(directory) / "Jarvis Assistant" / "config"
                self.assertEqual(expected, config.resolve_config_home())

    def test_migration_merges_without_overwriting_existing_values(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target_home = root / "new"
            target_home.mkdir()
            target = target_home / ".env"
            target.write_text(
                "HEL_FREELLMAPI_API_KEY=saved\n"
                "HEL_FREELLMAPI_MODEL=AUTO\n"
                "HEL_LLM_PROVIDER=ollama\n",
                encoding="utf-8",
            )
            old = root / "backend" / "config" / ".env"
            old.parent.mkdir(parents=True)
            old.write_text(
                "HEL_FREELLMAPI_API_KEY=old\n"
                "HEL_FREELLMAPI_BASE_URL=http://127.0.0.1:31415/v1\n"
                "HEL_FREELLMAPI_MODEL=gemini-3.7-flash\n"
                "HEL_LLM_PROVIDER=freellmapi\n",
                encoding="utf-8",
            )
            with patch.object(config, "CONFIG_HOME", target_home), patch.object(
                config, "BASE_DIR", root / "backend"
            ), patch.object(config.sys, "frozen", False, create=True):
                config._migrate_legacy_runtime_config()
            values = config._read_env_file(target)
            self.assertEqual("saved", values["HEL_FREELLMAPI_API_KEY"])
            self.assertEqual("http://127.0.0.1:31415/v1", values["HEL_FREELLMAPI_BASE_URL"])
            self.assertEqual("gemini-3.7-flash", values["HEL_FREELLMAPI_MODEL"])
            self.assertEqual("ollama", values["HEL_LLM_PROVIDER"])


class ProviderMergeTests(unittest.TestCase):
    def _current(self) -> dict[str, str]:
        return {
            "HEL_LLM_PROVIDER": "freellmapi",
            "HEL_LLM_ENABLED_PROVIDERS": "ollama,freellmapi",
            "HEL_FREELLMAPI_API_KEY": "saved-key",
            "HEL_FREELLMAPI_BASE_URL": "http://127.0.0.1:31415/v1",
            "HEL_FREELLMAPI_MODEL": "gemini-3.7-flash",
            "HEL_OLLAMA_BASE_URL": "http://127.0.0.1:11434",
            "HEL_OLLAMA_MODEL": "qwen3:8b",
        }

    def test_empty_base_url_does_not_erase_saved_value(self) -> None:
        captured = {}
        with patch.object(config_service, "read_runtime_config", return_value=self._current()), patch.object(
            config_service, "update_runtime_config", side_effect=lambda values: captured.update(values)
        ), patch.object(config_service.llm_service, "reload_config", return_value=None), patch.object(
            config_service, "get_settings_bundle", return_value={}
        ):
            config_service.save_llm_settings({
                "provider": "freellmapi",
                "enabled_providers": ["freellmapi"],
                "freellmapi_base_url": "",
                "freellmapi_model": "",
            })
        self.assertEqual("http://127.0.0.1:31415/v1", captured["HEL_FREELLMAPI_BASE_URL"])
        self.assertEqual("gemini-3.7-flash", captured["HEL_FREELLMAPI_MODEL"])
        self.assertNotIn("HEL_FREELLMAPI_API_KEY", captured)

    def test_saving_one_provider_keeps_other_enabled_providers(self) -> None:
        captured = {}
        with patch.object(config_service, "read_runtime_config", return_value=self._current()), patch.object(
            config_service, "update_runtime_config", side_effect=lambda values: captured.update(values)
        ), patch.object(config_service.llm_service, "reload_config", return_value=None), patch.object(
            config_service, "get_settings_bundle", return_value={}
        ):
            config_service.save_llm_settings({
                "provider": "freellmapi",
                "enabled_providers": ["freellmapi"],
            })
        enabled = set(captured["HEL_LLM_ENABLED_PROVIDERS"].split(","))
        self.assertEqual({"ollama", "freellmapi"}, enabled)
        self.assertEqual("freellmapi", captured["HEL_LLM_PROVIDER"])

    def test_connection_test_reuses_saved_base_url(self) -> None:
        with patch.object(config_service, "read_runtime_config", return_value=self._current()), patch.object(
            config_service.LocalLLMService,
            "test_connection_with_overrides",
            new=AsyncMock(return_value={"ok": True}),
        ) as mocked:
            asyncio.run(config_service.test_llm_settings({
                "provider": "freellmapi",
                "freellmapi_base_url": "",
            }))
        overrides = mocked.await_args.args[0]
        self.assertEqual("http://127.0.0.1:31415/v1", overrides["HEL_FREELLMAPI_BASE_URL"])


if __name__ == "__main__":
    unittest.main()
