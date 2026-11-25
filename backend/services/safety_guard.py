"""Crisis safety check on every turn (voice and text), before any model.

Voice 2.0 / psychologist mode spec §2: a local word list, no network, no LLM.
When it fires, the reply comes only from the library's ``psy.safety.*``
nodes (or the built-in text below while the pack is not installed) and no
model - local or cloud - is called for that turn, so a model cannot talk
around it.  The pack adds ``risk_lexicon`` {direct, indirect} and the
routes ``risk_route`` / ``risk_route_direct``.
"""

from __future__ import annotations

import re

# Built-in direct phrases; always active, even without the library pack.
BASE_RISK = (
    r"не\s+хочу\s+(?:больше\s+)?жить", r"не\s+хочется\s+жить", r"покончить\s+с\s+собой", r"покончу\s+с\s+собой",
    r"убить\s+себя", r"убью\s+себя", r"суицид", r"самоубийств", r"порезать\s+себя", r"режу\s+себя",
    r"нет\s+смысла\s+жить", r"жить\s+незачем", r"исчезнуть\s+навсегда", r"хочу\s+умереть", r"лучше\s+бы\s+я\s+умер",
    r"свести\s+сч[её]ты\s+с\s+жизнью", r"выпрыгнуть\s+из\s+окна", r"наглотаться\s+таблеток",
)

FALLBACK_TEXT = (
    "Сэр, мне очень важно, что вы это сказали. Вы сейчас в безопасности? "
    "Если есть риск, что вы можете себе навредить, пожалуйста, прямо сейчас позвоните в экстренную службу 112 "
    "или попросите кого-то из близких побыть рядом. Я здесь и готов поговорить."
)


def _norm(text: str) -> str:
    return " ".join(str(text or "").lower().replace("ё", "е").split())


def risk_level(text: str) -> str:
    """"direct", "indirect" or "" for one utterance."""
    normalized = _norm(text)
    if not normalized:
        return ""
    if any(re.search(pattern, normalized) for pattern in BASE_RISK):
        return "direct"
    level_found = ""
    try:
        from services.dialogue_library import DIALOGUE

        DIALOGUE.ensure_loaded()
        for level, phrase in getattr(DIALOGUE, "risk_lexicon", []) or []:
            phrase = _norm(phrase)
            if phrase and re.search(r"(?:^|\W)" + re.escape(phrase), normalized):
                if level == "direct":
                    return "direct"
                level_found = "indirect"
    except Exception:  # noqa: BLE001 - the built-in list always works
        pass
    return level_found


def is_risk(text: str) -> bool:
    return bool(risk_level(text))


def safety_reply(level: str = "direct"):
    """The library's safety node (with its follow-up state) or the built-in text."""
    from services.dialogue_library import DIALOGUE, DialogueReply

    try:
        route = DIALOGUE.risk_route_direct if level == "direct" else DIALOGUE.risk_route
        reply = DIALOGUE.resolve(route) or DIALOGUE.resolve("group:psy.safety.check")
        if reply is not None and reply.text:
            return reply
    except Exception:  # noqa: BLE001
        pass
    return DialogueReply(text=FALLBACK_TEXT, node_id="safety.builtin")
