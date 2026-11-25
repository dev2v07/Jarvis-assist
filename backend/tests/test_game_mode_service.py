"""GAME MODE voice/text commands publish a UI switch with the documented replies."""

from __future__ import annotations

import time
import unittest

from services.game_mode_service import GAME_MODE
from services.ui_events import since


class GameModeServiceTest(unittest.TestCase):
    def test_on_and_off(self):
        start = time.time() - 0.01
        on = GAME_MODE.parse("Джарвис, включи игровой режим")
        self.assertEqual(on.id, "game_mode.on")
        self.assertEqual(GAME_MODE.handle(on)["text"], "Игровой режим включён. Game Coach на связи.")
        off = GAME_MODE.parse("вернись в рабочий режим")
        self.assertEqual(GAME_MODE.handle(off)["text"], "Возвращаюсь в рабочий режим.")
        events = [e for e in since(start) if e["kind"] == "game_mode"]
        self.assertEqual([e["enabled"] for e in events], [True, False])

    def test_not_a_game_command(self):
        for text in ("расскажи про игры", "какая лучшая игра", "открой стим"):
            self.assertIsNone(GAME_MODE.parse(text), text)


if __name__ == "__main__":
    unittest.main()
