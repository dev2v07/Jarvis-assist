"""Bridge from voice/text turns to command services (contract: command_contract).

Voice 2.0 interim step before the full CommandDispatcher: the new services
(reminders, notes, calendar, game mode, map routes) are reached from both the
voice and the text chat through one place, including follow-up slot questions
("Когда напомнить, сэр?" -> "через 40 минут").

* parse() of every service is fast and side-effect free; the first match with
  the highest confidence wins.
* A ``needs_slot`` result is remembered per chat for a short time; the next
  utterance fills the slot.  A new command, "отмена" or the timeout drops it.
* Nothing here decides model routing; unmatched text returns ``None`` and the
  caller continues its usual path.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from dataclasses import replace

logger = logging.getLogger("jarvis.commands")

SLOT_TTL_SECONDS = 120.0
_CANCEL = re.compile(r"^\s*(?:отмена|отмени|не\s+надо|забудь|стоп|неважно|ничего)\s*[.!]*\s*$", re.IGNORECASE)


def _services() -> list:
    services = []
    for module, name in (
        ("services.reminder_service", "REMINDERS"),
        ("services.notes_service", "NOTES"),
        ("services.calendar_service", "CALENDAR"),
        ("services.game_mode_service", "GAME_MODE"),
        ("services.maps_service", "MAPS"),
    ):
        try:
            imported = __import__(module, fromlist=[name])
            services.append(getattr(imported, name))
        except Exception as error:  # noqa: BLE001 - an optional service must not break turns
            logger.warning("commands.service_unavailable module=%s error=%s", module, type(error).__name__)
    return services


class CommandBridge:
    def __init__(self, services: list | None = None) -> None:
        self._services = services
        self._pending: dict[str, dict] = {}
        self._lock = threading.Lock()

    @property
    def services(self) -> list:
        if self._services is None:
            self._services = _services()
        return self._services

    def _match(self, text: str, channel: str):
        best = None
        for service in self.services:
            try:
                match = service.parse(text, channel=channel)
            except Exception as error:  # noqa: BLE001
                logger.warning("commands.parse_failed service=%s error=%s", type(service).__name__, type(error).__name__)
                continue
            if match is not None and (best is None or match.confidence > best[1].confidence):
                best = (service, match)
        return best

    def _run(self, service, match, chat_id: str, channel: str) -> dict:
        try:
            outcome = service.handle(match, chat_id=chat_id, channel=channel)
        except Exception as error:  # noqa: BLE001
            logger.warning("commands.handle_failed id=%s error=%s", match.id, type(error).__name__)
            outcome = {"status": "error", "text": "Не получилось выполнить команду, сэр.", "risk": match.risk}
        outcome = dict(outcome or {})
        outcome.setdefault("status", "done")
        outcome.setdefault("text", "")
        outcome["command_id"] = match.id
        key = chat_id or "default"
        with self._lock:
            if outcome["status"] == "needs_slot" and outcome.get("slot"):
                self._pending[key] = {
                    "service": service, "match": match, "slot": outcome["slot"],
                    "expires": time.monotonic() + SLOT_TTL_SECONDS,
                }
            else:
                self._pending.pop(key, None)
        return outcome

    def handle(self, text: str, *, chat_id: str = "", channel: str = "voice") -> dict | None:
        """Run a command if ``text`` is one (or answers a pending question)."""
        text = str(text or "").strip()
        if not text:
            return None
        key = chat_id or "default"
        found = self._match(text, channel)
        if found is not None:  # a new command always wins over a pending question
            return self._run(found[0], found[1], chat_id, channel)
        with self._lock:
            pending = self._pending.get(key)
            if pending and pending["expires"] < time.monotonic():
                self._pending.pop(key, None)
                pending = None
        if not pending:
            return None
        if _CANCEL.match(text):
            with self._lock:
                self._pending.pop(key, None)
            return {"status": "done", "text": "Хорошо, сэр, отменил.", "risk": "safe",
                    "command_id": pending["match"].id}
        params = dict(pending["match"].params)
        params[pending["slot"]] = text
        return self._run(pending["service"], replace(pending["match"], params=params), chat_id, channel)

    def start(self, command_id: str, *, params: dict | None = None, chat_id: str = "", channel: str = "voice") -> dict | None:
        """Run a command by id (dialogue ``command:<id>`` targets), asking slots as usual."""
        from services.command_contract import CommandMatch

        prefix = str(command_id).split(".", 1)[0]  # reminder.create -> reminder_service
        for service in self.services:
            if type(service).__module__.rsplit(".", 1)[-1].startswith(prefix):
                return self._run(service, CommandMatch(command_id, dict(params or {}), risk="safe"), chat_id, channel)
        return None

    def claims(self, text: str, *, chat_id: str = "", channel: str = "text") -> bool:
        """Would ``handle`` take this text?  No side effects (parse only)."""
        text = str(text or "").strip()
        return bool(text) and (self._match(text, channel) is not None or self.has_pending(chat_id))

    def has_pending(self, chat_id: str = "") -> bool:
        with self._lock:
            pending = self._pending.get(chat_id or "default")
            return bool(pending and pending["expires"] >= time.monotonic())


COMMANDS = CommandBridge()
