"""Settings → ПЕРСОНАЛИЗАЦИЯ: optional home address is saved and sent to the backend."""

from __future__ import annotations

import unittest

from pages.settings.sections.personalization import build_personalization_section, push_home_address


class _Label:
    def __init__(self):
        self.text = ""

    def setText(self, text):
        self.text = text


class _Owner:
    def __init__(self):
        self.assistant_label = _Label()
        self.calls = []

    def _run_network_operation(self, operation, callback, error_callback, **kwargs):
        self.calls.append((operation, kwargs))
        self.callback, self.error_callback = callback, error_callback


class HomeAddressSettingTest(unittest.TestCase):
    def test_field_is_declared_and_saved_through_backend(self):
        seen = {}

        def section_page(title, hint, **kwargs):
            seen.update(kwargs)

        owner = _Owner()
        build_personalization_section(owner, section_page)
        self.assertIn("home_address", [key for key, _label, _default in seen["fields"]])
        seen["on_save"]({"home_address": "Город, улица Пример 5"})
        self.assertEqual(owner.calls, [("home-address-save", {"payload": {"address": "Город, улица Пример 5"}})])
        owner.callback({"found": "5, улица Пример, Город, Область, Россия"})
        self.assertIn("5, улица Пример, Город", owner.assistant_label.text)

    def test_not_found_and_cleared_messages(self):
        owner = _Owner()
        push_home_address(owner, "Нигде")
        owner.callback({"found": None})
        self.assertIn("не нашла", owner.assistant_label.text)
        push_home_address(owner, "")
        owner.callback({"found": None})
        self.assertIn("очищен", owner.assistant_label.text)


if __name__ == "__main__":
    unittest.main()
