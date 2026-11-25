"""GAME MODE by voice/text, as documented (jarvis-assist.pro/docs, «Game Coach»).

«Включи игровой режим» -> HUD switches to GAME MODE and opens Game Coach;
reply «Игровой режим включён. Game Coach на связи.»
«Вернись в рабочий режим» -> DESK MODE; reply «Возвращаюсь в рабочий режим.»
The desktop UI receives the switch through services.ui_events.
"""

from __future__ import annotations

import re

from services.command_contract import CommandMatch, result
from services.ui_events import publish

TRIGGER_PHRASES = (
    "включи игровой режим", "перейди в игровой режим", "запусти игровой режим", "игровой режим",
    "включи режим игры", "я хочу поиграть", "давай играть", "открой game coach", "открой гейм коуч",
    "вернись в рабочий режим", "рабочий режим", "выключи игровой режим", "отключи игровой режим",
    "выйди из игрового режима",
)

ON = re.compile(r"(?:включи|перейди\s+в|запусти|открой)\s+(?:игров\w+\s+режим|режим\s+игры|game\s+mode|гейм\s+мод|game\s+coach|гейм\s+коуч\w*)"
                r"|игровой\s+режим|я\s+хочу\s+поиграть|давай\s+(?:играть|поиграем)")
OFF = re.compile(r"(?:вернись|перейди|переключись)\s+(?:в|на)\s+рабочий\s+режим|рабочий\s+режим|"
                 r"(?:выключи|отключи|закрой)\s+(?:игров\w+\s+режим|game\s+mode|гейм\s+мод)|выйди\s+из\s+игрового\s+режима")


def _norm(text: str) -> str:
    value = " ".join(str(text or "").lower().replace("ё", "е").split())
    return re.sub(r"^(?:джарвис|jarvis)[,.!?\s]+", "", value).strip(" .!?")


class GameModeService:
    def parse(self, text: str, *, channel: str = "voice") -> CommandMatch | None:
        g = _norm(text)
        if OFF.fullmatch(g):
            return CommandMatch("game_mode.off")
        if ON.fullmatch(g):
            return CommandMatch("game_mode.on")
        return None

    def handle(self, match: CommandMatch, *, chat_id: str = "", channel: str = "voice") -> dict:
        if match.id == "game_mode.on":
            publish("game_mode", enabled=True)
            return result("done", "Игровой режим включён. Game Coach на связи.")
        if match.id == "game_mode.off":
            publish("game_mode", enabled=False)
            return result("done", "Возвращаюсь в рабочий режим.")
        return result("error", "Не понял команду игрового режима.")


GAME_MODE = GameModeService()
