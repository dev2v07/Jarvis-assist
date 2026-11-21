"""Regression test for the extracted AI provider settings section."""

from __future__ import annotations

import unittest

from PySide6.QtWidgets import QApplication, QDialog, QPushButton, QWidget

from frontend.features.settings.switch import ProviderSwitch
from frontend.pages.settings.sections.ai import build_ai_section


class _AIOwner(QWidget):
    accent_hex = "#00AAFF"

    def _sync_chat_model_from_settings(self, _data):
        pass


class _FakeProviderDialog(QDialog):
    instances = []

    def __init__(self, owner, provider_id=None):
        super().__init__(owner)
        self.owner = owner
        self.provider_id = provider_id
        self.shown = False
        type(self).instances.append(self)

    def show(self):
        self.shown = True
        super().show()


class ProviderSectionRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_configure_provider_opens_dialog_with_real_owner(self):
        _FakeProviderDialog.instances.clear()
        owner = _AIOwner()
        page = build_ai_section(
            owner,
            start_network_operation=lambda *_args, **_kwargs: None,
            short_model_list=lambda models: ", ".join(models),
            ProviderSwitch=ProviderSwitch,
            AIProviderDialog=_FakeProviderDialog,
            _ui_trace=lambda *_args, **_kwargs: None,
        )
        buttons = [
            button for button in page.findChildren(QPushButton)
            if button.objectName() == "providerConfigure"
        ]
        self.assertTrue(buttons)
        buttons[0].click()
        self.app.processEvents()
        self.assertTrue(_FakeProviderDialog.instances)
        dialog = _FakeProviderDialog.instances[0]
        self.assertIs(dialog.owner, owner)
        self.assertTrue(dialog.shown)
        self.assertEqual(dialog.provider_id, "ollama")
