"""Regression checks for the provider UI and chat model inheritance."""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QComboBox, QLabel, QWidget

from frontend.jarvis_ui import AIProviderDialog, JarvisUI

FRONTEND_DIR = Path(__file__).resolve().parents[1]
SOURCE = "\n".join(
    path.read_text(encoding="utf-8")
    for path in sorted(FRONTEND_DIR.rglob("*.py"))
    if "tests" not in path.parts and "__pycache__" not in path.parts
)

FREELMAPI_BUNDLE = {
    "provider": "freellmapi",
    "enabled_providers": ["freellmapi"],
    "llm_connection": {"ok": True, "model": "AUTO"},
    "config": {
        "HEL_FREELLMAPI_BASE_URL": "http://127.0.0.1:31415/v1",
        "HEL_FREELLMAPI_MODEL": "AUTO",
        "HEL_OLLAMA_BASE_URL": "http://127.0.0.1:11434",
        "HEL_OLLAMA_MODEL": "qwen3:8b",
    },
}

OLLAMA_BUNDLE = {
    "provider": "ollama",
    "enabled_providers": ["ollama"],
    "llm_connection": {"ok": True, "model": "qwen3:8b"},
    "config": {
        "HEL_FREELLMAPI_BASE_URL": "http://127.0.0.1:31415/v1",
        "HEL_OLLAMA_BASE_URL": "http://127.0.0.1:11434",
        "HEL_OLLAMA_MODEL": "qwen3:8b",
    },
}


class _Owner(QWidget):
    def __init__(self):
        super().__init__()
        self.visual_settings = {"transparent_background": False, "window_opacity": 100}

    def dialog_stylesheet(self):
        return ""


class _ChatModelProbe(QWidget):
    _sync_chat_model_from_settings = JarvisUI._sync_chat_model_from_settings
    _apply_chat_model_settings = JarvisUI._apply_chat_model_settings
    _apply_chat_model_catalog = JarvisUI._apply_chat_model_catalog
    _chat_model_catalog_failed = JarvisUI._chat_model_catalog_failed
    _chat_model_failed = JarvisUI._chat_model_failed
    _set_chat_model = JarvisUI._set_chat_model
    on_chat_model_changed = JarvisUI.on_chat_model_changed

    def __init__(self):
        super().__init__()
        self._chat_model_generation = 0
        self._chat_provider = None
        self._chat_model_confirmed = None
        self._chat_active_base_url = ""
        self._chat_provider_base_url = ""
        self._closing_after_jobs = False
        self.chat_model_combo = QComboBox()
        self.chat_subtitle = QLabel()
        self.requests = []
        self.status_dots = []

    def _run_network_operation(self, operation, callback, error_callback, **kwargs):
        self.requests.append((operation, callback, error_callback, kwargs))

    def _set_chat_status_dot(self, color, text):
        self.status_dots.append((color, text))


class ProviderDialogRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_payload_activates_exactly_one_provider(self):
        owner = _Owner()
        dialog = AIProviderDialog(owner, "freellmapi")
        dialog.provider.setCurrentText("freellmapi")
        dialog.base.setText("http://127.0.0.1:31415/v1")
        dialog._set_model_choices(["AUTO"], "AUTO")

        payload = dialog.payload()

        self.assertEqual(payload["provider"], "freellmapi")
        self.assertEqual(payload["enabled_providers"], ["freellmapi"])
        dialog.deleteLater()
        owner.deleteLater()

    def test_dialog_has_one_geometry_and_closes_after_save(self):
        owner = _Owner()
        dialog = AIProviderDialog(owner, "ollama")
        dialog.show()
        self.app.processEvents()
        initial = dialog.size()

        dialog._apply_models({"models": ["qwen3:8b", "qwen3:27b"]})
        self.app.processEvents()
        self.assertLessEqual(abs(dialog.width() - initial.width()), 40)

        dialog._set_model_choices(["qwen3:27b"], "qwen3:27b")
        dialog._apply_saved_provider(
            {
                "provider": "ollama",
                "llm_connection": {"ok": True, "model": "qwen3:27b"},
                "config": {
                    "HEL_OLLAMA_BASE_URL": "http://127.0.0.1:11434",
                    "HEL_OLLAMA_MODEL": "qwen3:27b",
                },
            }
        )
        self.app.processEvents()

        self.assertFalse(dialog.isVisible())
        dialog.deleteLater()
        owner.deleteLater()

    def test_long_model_catalogue_does_not_resize_the_dialog(self):
        owner = _Owner()
        # The dialog loads its config and model list from the local backend
        # on open; when a real Jarvis answers on that port its reply
        # ("Провайдер недоступен…") raced this test's status assertion.
        no_network = patch.object(AIProviderDialog, "_run_provider_operation", lambda *a, **k: None)
        no_network.start()
        self.addCleanup(no_network.stop)
        dialog = AIProviderDialog(owner, "ollama")
        dialog.show()
        self.app.processEvents()
        initial_width = dialog.width()
        long_models = [
            f"hf.co/some-organisation/a-very-long-model-name-{index}-GGUF:Q4_K_M"
            for index in range(40)
        ]

        dialog._apply_models({"models": long_models})
        self.app.processEvents()

        self.assertLessEqual(dialog.width(), initial_width + 40)
        self.assertLessEqual(dialog.width(), 800)
        self.assertTrue(dialog.status.wordWrap())
        self.assertEqual(
            dialog.model.sizeAdjustPolicy(),
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon,
        )
        self.assertIn("всего 40", dialog.status.text())

        dialog._apply_models({"models": []})
        self.app.processEvents()
        self.assertLessEqual(dialog.width(), 800)
        dialog.deleteLater()
        owner.deleteLater()

    def test_panel_derives_single_active_card(self):
        block = SOURCE.split("def load_data(data):", 1)[1].split("def test_all():", 1)[0]
        self.assertIn('enabled.add(active["value"])', block)
        self.assertNotIn("enabled.update(", block)

    def test_startup_loads_the_chat_model(self):
        self.assertIn("QTimer.singleShot(0, owner.load_chat_model)", SOURCE)

    def test_malformed_model_catalogue_does_not_crash(self):
        owner = _Owner()
        dialog = AIProviderDialog(owner, "ollama")
        dialog.show()
        self.app.processEvents()

        dialog._apply_models({"models": "not-a-list"})
        self.assertLessEqual(len(dialog.status.text()), 200)
        dialog._apply_models(["unexpected"])
        self.assertLessEqual(len(dialog.status.text()), 200)

        dialog.deleteLater()
        owner.deleteLater()


class ChatModelInheritanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_switching_provider_updates_chat_model(self):
        probe = _ChatModelProbe()

        probe._sync_chat_model_from_settings(dict(FREELMAPI_BUNDLE))

        self.assertEqual(probe._chat_provider, "freellmapi")
        self.assertEqual(probe._chat_model_confirmed, "AUTO")
        self.assertEqual(probe.chat_model_combo.currentText(), "AUTO")
        self.assertEqual(probe._chat_active_base_url, "http://127.0.0.1:31415/v1")
        self.assertIn("freellmapi", probe.chat_subtitle.text().lower())
        self.assertTrue(any(item[0] == "models" for item in probe.requests))
        probe.deleteLater()

    def test_model_change_keeps_the_active_provider(self):
        probe = _ChatModelProbe()
        probe._sync_chat_model_from_settings(dict(FREELMAPI_BUNDLE))
        probe.requests.clear()

        probe.on_chat_model_changed("auto")

        operation, _success, _error, kwargs = probe.requests[-1]
        self.assertEqual(operation, "save")
        self.assertEqual(kwargs["payload"]["provider"], "freellmapi")
        self.assertEqual(kwargs["payload"]["freellmapi_model"], "auto")
        self.assertEqual(kwargs["payload"]["enabled_providers"], ["freellmapi"])
        self.assertEqual(
            kwargs["payload"]["freellmapi_base_url"], "http://127.0.0.1:31415/v1"
        )
        probe.deleteLater()

    def test_returning_to_ollama_restores_its_model(self):
        probe = _ChatModelProbe()
        probe._sync_chat_model_from_settings(dict(FREELMAPI_BUNDLE))

        probe._sync_chat_model_from_settings(dict(OLLAMA_BUNDLE))

        self.assertEqual(probe._chat_provider, "ollama")
        self.assertEqual(probe._chat_model_confirmed, "qwen3:8b")
        self.assertEqual(probe.chat_model_combo.currentText(), "qwen3:8b")

        probe.requests.clear()
        probe.on_chat_model_changed("qwen3:27b")
        _operation, _success, _error, kwargs = probe.requests[-1]
        self.assertEqual(kwargs["payload"]["provider"], "ollama")
        self.assertEqual(kwargs["payload"]["ollama_model"], "qwen3:27b")
        self.assertEqual(kwargs["payload"]["enabled_providers"], ["ollama"])
        self.assertEqual(
            kwargs["payload"]["ollama_base_url"], "http://127.0.0.1:11434"
        )
        probe.deleteLater()

    def test_unchanged_provider_and_model_do_not_refetch(self):
        probe = _ChatModelProbe()
        probe._sync_chat_model_from_settings(dict(OLLAMA_BUNDLE))
        probe.requests.clear()

        probe._sync_chat_model_from_settings(dict(OLLAMA_BUNDLE))

        self.assertEqual(probe.requests, [])
        probe.deleteLater()

    def test_send_command_issues_one_chat_request(self):
        body = SOURCE.split("def send_command(", 1)[1].split("def _start_runtime_delta_worker", 1)[0]
        self.assertEqual(body.count("_run_network_operation("), 1)
        self.assertNotIn("load_chat_model", body)
        self.assertNotIn("load_chat_model()", body)


if __name__ == "__main__":
    unittest.main()
