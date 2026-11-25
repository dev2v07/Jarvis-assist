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


# -- dialogue prompts (library pack C) ----------------------------------------

_PACK_C = None


def _pack_c() -> dict[str, list[str]]:
    global _PACK_C
    if _PACK_C is None:
        import json
        from pathlib import Path

        path = Path(__file__).resolve().parents[2] / "data/Bible/.internal/sources/dialogue/pack_c_commands.json"
        groups: dict[str, list[str]] = {}
        try:
            for node in json.loads(path.read_text(encoding="utf-8")).get("nodes", []):
                if node.get("group") and node.get("text"):
                    groups.setdefault(node["group"], []).append(node["text"])
        except (OSError, ValueError):
            pass
        _PACK_C = groups
    return _PACK_C


def prompt(group: str, fallback: str) -> str:
    """A variant of the library prompt `group` (random, for variety)."""
    import random

    variants = _pack_c().get(group)
    return random.choice(variants) if variants else fallback


def ask_slot(slot: str, group: str, fallback: str, **extra) -> dict:
    return result("needs_slot", prompt(group, fallback), slot=slot, prompt_node_id=group, **extra)
