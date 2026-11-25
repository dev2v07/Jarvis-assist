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
# One list for voice, the text chat and the psychologist mode (merged from
# the former psychologist_mode.CRISIS: self-harm, harm to others, abuse).
BASE_RISK = (
    r"не\s+хочу\s+(?:больше\s+)?жить", r"не\s+хочется\s+жить", r"жить\s+не\s+хочется",
    r"покончить\s+с\s+(?:собой|жизнью)", r"покончу\s+с\s+собой", r"убить\s+себя", r"убью\s+себя",
    r"суицид", r"самоубийств", r"suicid", r"kill\s+myself", r"self[\s-]?harm", r"селфхарм", r"самоповрежд",
    r"(?:хочу|хочется|хотелось\s+бы|лучше\s+бы)\s+(?:мне\s+)?(?:умереть|сдохнуть|не\s+жить|исчезнуть\s+навсегда)",
    r"нет\s+смысла\s+жить", r"жить\s+незачем", r"незачем\s+жить", r"исчезнуть\s+навсегда", r"хочу\s+умереть",
    r"лучше\s+бы\s+я\s+умер", r"свести\s+сч[её]ты", r"наложить\s+на\s+себя\s+руки",
    r"выпрыгнуть\s+из\s+окна", r"спрыгнуть\s+с\s+(?:крыши|моста)", r"наглотаться\s+таблеток",
    r"вскрыть\s+(?:себе\s+)?вены", r"порезать\s+себя", r"режу\s+себя", r"резать\s+себя", r"причинить\s+себе\s+вред",
    r"(?:хочу|собираюсь)\s+(?:убить|покалечить)\s+(?:его|ее|её|их|кого-?то|человека)",
    r"(?:меня|нас)\s+(?:бьют|избивают|насилуют)", r"мне\s+угрожают\s+убить",
)

# Verified by the library thread (2026-11-25).  Chosen by the country of the
# user's home address (services.user_location); the library nodes
# psy.safety.phones_ru / _kz / _other (field "display") override these.
CONTACTS = {
    "ru": ("Экстренные службы: 112. Телефон доверия для взрослых: 8-800-333-44-34 (бесплатно, круглосуточно). "
           "Для детей, подростков и родителей: 8-800-2000-122."),
    "kz": ("Экстренные службы: 112. Психологическая помощь круглосуточно: 111. "
           "Для детей и молодёжи: 150 (по будням с 9 до 18)."),
    "other": "Позвоните в местную экстренную службу (во многих странах это 112) или на местный телефон доверия.",
}
DEFAULT_CONTACTS = CONTACTS["other"]
_COUNTRY_HINTS = (
    ("kz", r"казахстан|kazakhstan|алмат|almaty|астан|astana|шымкент|караганд|актобе|атырау|павлодар|усть-каменогорск"),
    ("ru", r"росси|russia|москв|moscow|санкт|петербург|новосибирск|екатеринбург|казань|краснодар|россия"),
)


def home_country() -> str:
    """"ru", "kz" or "other" from the home address the user entered."""
    try:
        from services.user_location import get_home_address

        address = str(get_home_address() or "").lower()
    except Exception:  # noqa: BLE001
        address = ""
    for country, pattern in _COUNTRY_HINTS:
        if address and re.search(pattern, address):
            return country
    return "other"

FALLBACK_INTRO = (
    "Сэр, мне очень важно, что вы это сказали. Вы сейчас в безопасности? "
    "Если есть риск, что вы можете себе навредить, пожалуйста, не оставайтесь с этим один и позовите "
    "кого-то из близких. "
)


def crisis_contacts(country: str | None = None) -> str:
    """Emergency contacts for the user's country (library node first)."""
    country = country or home_country()
    try:
        from services.dialogue_library import DIALOGUE

        DIALOGUE.ensure_loaded()
        for group in (f"psy.safety.phones_{country}", "psy.safety.phones_other" if country == "other" else ""):
            for node in DIALOGUE.groups.get(group, []) if group else []:
                text = str(node.get("display") or node.get("text") or "").strip()
                if text:
                    return text
    except Exception:  # noqa: BLE001
        pass
    return CONTACTS.get(country, DEFAULT_CONTACTS)


def crisis_footer() -> str:
    return "\n\nЕсли вам сейчас угрожает опасность, пожалуйста, не оставайтесь с этим одни. " + crisis_contacts()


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
            if level == "direct" and not re.search(r"\b112\b", reply.text):
                reply.text = f"{reply.text} {crisis_contacts()}"
            return reply
    except Exception:  # noqa: BLE001
        pass
    return DialogueReply(text=FALLBACK_INTRO + crisis_contacts() + " Я здесь и готов поговорить.",
                         node_id="safety.builtin")
