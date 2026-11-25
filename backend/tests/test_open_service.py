"""app.open / folder.open contract with the "name" slot."""

from __future__ import annotations

import unittest
from unittest import mock

from services.app_command_service import OPEN
from services.window_control_service import WindowActionResult


class OpenServiceTest(unittest.TestCase):
    def test_slot_then_open_app(self):
        match = OPEN.parse("Джарвис, открой")
        self.assertEqual(match.id, "app.open")
        reply = OPEN.handle(match)
        self.assertEqual((reply["status"], reply["slot"], reply["prompt_node_id"]), ("needs_slot", "name", "app.open.ask_name"))
        match.params["name"] = "телеграм"
        fake = mock.Mock()
        fake.open.return_value = WindowActionResult("SUCCESS", "«Telegram» открыт и активирован.")
        with mock.patch("services.app_command_service.APP_COMMANDS._app_control", fake):
            done = OPEN.handle(match)
        fake.open.assert_called_once_with("телеграм")
        self.assertEqual(done["status"], "done")

    def test_folder_slot_and_routing(self):
        folder = OPEN.parse("открой папку")
        self.assertEqual((folder.id, OPEN.handle(folder)["prompt_node_id"]), ("folder.open", "folder.open.ask_name"))
        self.assertEqual(OPEN.parse("открой папку загрузки").params["name"], "загрузки")

    def test_other_commands_are_not_taken(self):
        for text in ("открой сайт youtube.com", "открой заметки", "открой маршрут до дома", "расскажи анекдот"):
            self.assertIsNone(OPEN.parse(text), text)


if __name__ == "__main__":
    unittest.main()
