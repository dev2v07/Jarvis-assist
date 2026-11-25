"""Phrases and safety rules of the PSYCHOLOGIST chat mode.

Pure functions only (no I/O) so the planner can call them on every turn.
"""

from __future__ import annotations

import re

PSYCHOLOGIST_MODE_NAME = "PSYCHOLOGIST"

_PSY = r"(?:психолог\w*|психотерапевт\w*|психотерап\w*)"
_SESSION = r"(?:психологическ\w+\s+|терапевтическ\w+\s+)?(?:сесси\w+|сеанс\w*)"

ON = re.compile(
    rf"(?:включи|включай|запусти|активируй|открой|перейди\s+в|переключись\s+в|давай)\s+режим\w*\s+{_PSY}"
    rf"|режим\w*\s+{_PSY}"
    rf"|(?:давай\s+)?(?:проведем|проведём|начнем|начнём|начать|провести)\s+(?:с\s+тобой\s+)?{_SESSION}(?:\s+с\s+{_PSY})?"
    rf"|(?:будь|побудь|стань)\s+(?:моим\s+|мне\s+)?{_PSY}"
    rf"|мне\s+нужен\s+{_PSY}"
)
OFF = re.compile(
    rf"(?:выключи|отключи|закрой|заверши|выйди\s+из)\s+режим\w*\s+{_PSY}"
    rf"|(?:давай\s+)?(?:закончим|завершим|заканчиваем|завершаем|закончить|завершить)\s+(?:нашу\s+|эту\s+)?{_SESSION}"
    rf"|(?:конец|окончание)\s+{_SESSION}"
)

# Crisis detection and emergency contacts are shared with Voice Mode and the
# ordinary chat (services.safety_guard): one word list (+ the library's
# risk_lexicon) and contacts chosen by the country of the user's home
# address.  051 is no longer used: it only works from Moscow landlines.
from services.safety_guard import crisis_contacts, crisis_footer  # noqa: E402


def __getattr__(name: str):
    # CRISIS_FOOTER / OPENING_TEXT follow the current home address.
    if name == "CRISIS_FOOTER":
        return crisis_footer()
    if name == "OPENING_TEXT":
        return opening_text()
    raise AttributeError(name)


def opening_text() -> str:
    return (
        "Режим психолога включён. Я рядом и готов выслушать.\n\n"
        "Как это устроено: мы обсудим то, что вас беспокоит, я буду задавать "
        "вопросы по одному, помогу разобраться в мыслях и чувствах и, если захотите, "
        "попробуем техники из когнитивно-поведенческой терапии, ACT и практик "
        "саморегуляции. Разговор остаётся в этом чате на вашем компьютере.\n\n"
        "Важно: я ИИ-помощник, а не врач: не ставлю диагнозы и не назначаю "
        "лекарства. Если вам когда-нибудь будет угрожать опасность: " + crisis_contacts() + "\n\n"
        "Завершить сессию можно фразой «закончим сессию». С чем вы пришли сегодня?"
    )


def normalize(text: str) -> str:
    value = " ".join(str(text or "").lower().replace("ё", "е").split())
    value = re.sub(r"^(?:джарвис|jarvis)[,.!?\s]+", "", value)
    return value.strip(" .!?,")


def parse_switch(text: str) -> str | None:
    """Return "on", "off" or None for an explicit mode switch phrase."""

    g = normalize(text)
    if not g:
        return None
    if OFF.fullmatch(g):
        return "off"
    if ON.fullmatch(g):
        return "on"
    return None


def is_crisis(text: str) -> bool:
    from services.safety_guard import risk_level

    return bool(risk_level(normalize(text)))
