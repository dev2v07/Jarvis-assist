"""Shared contract for command services used by the CommandDispatcher.

parse(text, *, channel) -> CommandMatch | None   (no side effects, no network, < 20 ms)
handle(match, *, chat_id, channel) -> dict        {status, text, risk}
status: done | needs_confirmation | not_available | error
"""

from __future__ import annotations

from dataclasses import dataclass, field

PRO_ONLY_TEXT = "Эта функция доступна в Jarvis PRO, сэр."


@dataclass(frozen=True)
class CommandMatch:
    id: str
    params: dict = field(default_factory=dict)
    risk: str = "safe"  # safe | state | critical
    confidence: float = 1.0


def result(status: str, text: str, risk: str = "safe", **extra) -> dict:
    return {"status": status, "text": text, "risk": risk, **extra}
