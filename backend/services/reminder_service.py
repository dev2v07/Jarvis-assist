"""Reminders: «напомни через 20 минут проверить духовку», «напомни завтра в 9 позвонить маме».

Persistent (``<data>/reminders.json``), survive restarts.  A background
scheduler (``start_scheduler``) calls the registered notifiers when a
reminder is due; missed reminders (Jarvis was off) fire right after start.

Contract: see services/command_contract.py.
"""

from __future__ import annotations

import json
import re
import threading
import time
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

from services.command_contract import CommandMatch, ask_slot, result

# Declarative trigger list (checked by tests for overlaps with commands.yaml).
TRIGGER_PHRASES = (
    "напомни ...", "напомни мне ...", "поставь напоминание ...", "создай напоминание ...",
    "какие у меня напоминания", "покажи напоминания", "список напоминаний",
    "отмени напоминание ...", "удали напоминание ...", "удали все напоминания", "отмени все напоминания",
)

NUMBER_WORDS = {
    "ноль": 0, "один": 1, "одну": 1, "одна": 1, "два": 2, "две": 2, "три": 3, "четыре": 4, "пять": 5,
    "шесть": 6, "семь": 7, "восемь": 8, "девять": 9, "десять": 10, "одиннадцать": 11, "двенадцать": 12,
    "тринадцать": 13, "четырнадцать": 14, "пятнадцать": 15, "шестнадцать": 16, "семнадцать": 17,
    "восемнадцать": 18, "девятнадцать": 19, "двадцать": 20, "тридцать": 30, "сорок": 40, "пятьдесят": 50,
}


def _norm(text: str) -> str:
    value = " ".join(str(text or "").lower().replace("ё", "е").split())
    value = re.sub(r"^(?:джарвис|jarvis)[,.!?\s]+", "", value)
    return value.strip(" .!?")


def words_to_digits(text: str) -> str:
    """'через двадцать пять минут' -> 'через 25 минут' (Vosk outputs words)."""
    tokens = text.split()
    out, i = [], 0
    while i < len(tokens):
        value = NUMBER_WORDS.get(tokens[i])
        if value is None:
            out.append(tokens[i])
            i += 1
            continue
        total = value
        if value >= 20 and value % 10 == 0 and i + 1 < len(tokens) and NUMBER_WORDS.get(tokens[i + 1], 99) < 10:
            total += NUMBER_WORDS[tokens[i + 1]]
            i += 1
        out.append(str(total))
        i += 1
    return " ".join(out)


TIME_PATTERNS = [
    (re.compile(r"через\s+полчаса"), lambda m, now: now + timedelta(minutes=30)),
    (re.compile(r"через\s+полтора\s+часа"), lambda m, now: now + timedelta(minutes=90)),
    (re.compile(r"через\s+(?:(\d+)\s+)?(минут\w*|час\w*|секунд\w*|дн\w*|день)"),
     lambda m, now: now + timedelta(**{
         ("minutes" if m.group(2).startswith("минут") else "hours" if m.group(2).startswith("час")
          else "seconds" if m.group(2).startswith("секунд") else "days"): int(m.group(1) or 1)})),
    (re.compile(r"(?:(завтра|послезавтра|сегодня)\s+)?в\s+(\d{1,2})(?:[:.\s](\d{2}))?(?:\s*(?:час\w*|утра|вечера|дня|ночи))*"),
     None),  # handled in _at
    (re.compile(r"(завтра|послезавтра)(?:\s+утром)?"), None),
]


def _at(match: re.Match, now: datetime, text: str) -> datetime | None:
    day_word, hour, minute = match.group(1), int(match.group(2)), int(match.group(3) or 0)
    if hour > 23 or minute > 59:
        return None
    if re.search(r"вечера|дня", text[match.start():match.end() + 8]) and hour < 12:
        hour += 12
    when = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if day_word == "завтра":
        when += timedelta(days=1)
    elif day_word == "послезавтра":
        when += timedelta(days=2)
    elif when <= now:
        when += timedelta(days=1)  # "в 9" said at 10:00 means tomorrow
    return when


def parse_when(text: str, now: datetime) -> tuple[datetime | None, str]:
    """Return (due time, text without the time expression)."""
    for pattern, compute in TIME_PATTERNS:
        match = pattern.search(text)
        if not match:
            continue
        if compute is not None:
            when = compute(match, now)
        elif match.re.pattern.startswith("(?:(завтра"):
            when = _at(match, now, text)
        else:
            days = 1 if match.group(1) == "завтра" else 2
            when = (now + timedelta(days=days)).replace(hour=9, minute=0, second=0, microsecond=0)
        rest = (text[:match.start()] + " " + text[match.end():]).strip()
        return when, " ".join(rest.split())
    return None, text


@dataclass
class Reminder:
    id: str
    text: str
    due: str  # ISO local time
    created: str
    chat_id: str = ""
    done: bool = False


def _spoken_time(when: datetime, now: datetime) -> str:
    if when.date() == now.date():
        day = "сегодня"
    elif when.date() == (now + timedelta(days=1)).date():
        day = "завтра"
    else:
        day = when.strftime("%d.%m")
    return f"{day} в {when.hour}:{when.minute:02d}"


class ReminderService:
    def __init__(self, path: Path | None = None, clock: Callable[[], datetime] = datetime.now) -> None:
        if path is None:
            try:
                from config import DATA_DIR

                path = Path(DATA_DIR) / "reminders.json"
            except Exception:
                path = Path(__file__).resolve().parents[2] / "data" / "reminders.json"
        self.path = Path(path)
        self.clock = clock
        self._lock = threading.RLock()
        self._notifiers: list[Callable[[Reminder], None]] = []
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    # -- storage -------------------------------------------------------------
    def _load(self) -> list[Reminder]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return [Reminder(**item) for item in data.get("reminders", [])]
        except (OSError, ValueError, TypeError):
            return []

    def _save(self, items: list[Reminder]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"version": 1, "reminders": [asdict(r) for r in items]},
                                  ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def pending(self) -> list[Reminder]:
        with self._lock:
            return sorted((r for r in self._load() if not r.done), key=lambda r: r.due)

    def add(self, text: str, when: datetime, chat_id: str = "") -> Reminder:
        with self._lock:
            items = self._load()
            reminder = Reminder(uuid.uuid4().hex[:10], text, when.isoformat(timespec="seconds"),
                                self.clock().isoformat(timespec="seconds"), chat_id)
            items.append(reminder)
            self._save(items)
            return reminder

    def cancel(self, fragment: str = "") -> int:
        with self._lock:
            items = self._load()
            hit = [r for r in items if not r.done and (not fragment or fragment in r.text.lower())]
            for r in hit:
                r.done = True
            self._save(items)
            return len(hit)

    # -- contract --------------------------------------------------------------
    def parse(self, text: str, *, channel: str = "voice") -> CommandMatch | None:
        g = words_to_digits(_norm(text))
        if re.fullmatch(r"(?:какие\s+у\s+меня\s+напоминания|покажи\s+(?:мои\s+)?напоминания|список\s+напоминаний|"
                        r"что\s+я\s+(?:просил|просила)\s+напомнить)", g):
            return CommandMatch("reminder.list")
        match = re.fullmatch(r"(?:отмени|удали)\s+(все\s+)?напоминани\w*(?:\s+(?:про|о|об)\s+(.+))?", g)
        if match:
            if match.group(1):
                return CommandMatch("reminder.cancel_all", risk="state")
            return CommandMatch("reminder.cancel", {"about": (match.group(2) or "").strip()}, risk="state")
        match = re.fullmatch(r"(?:напомни(?:\s+мне)?|поставь\s+напоминание|создай\s+напоминание)\s*(.*)", g)
        if not match:
            return None
        body = re.sub(r"^(?:о\s+том,?\s+что|что|чтобы|про|о)\s+", "", match.group(1).strip())
        return CommandMatch("reminder.create", {"raw": body}, risk="safe")

    def handle(self, match: CommandMatch, *, chat_id: str = "", channel: str = "voice") -> dict:
        now = self.clock()
        if match.id == "reminder.list":
            items = self.pending()
            if not items:
                return result("done", "Активных напоминаний нет, сэр.")
            parts = [f"{_spoken_time(datetime.fromisoformat(r.due), now)} — {r.text}" for r in items[:5]]
            more = f" И ещё {len(items) - 5}." if len(items) > 5 else ""
            return result("done", "Напоминания: " + "; ".join(parts) + "." + more)
        if match.id == "reminder.cancel_all":
            count = self.cancel()
            return result("done", f"Отменил напоминаний: {count}." if count else "Активных напоминаний нет, сэр.", "state")
        if match.id == "reminder.cancel":
            about = match.params.get("about", "")
            count = self.cancel(about)
            if not count:
                return result("done", "Такого напоминания не нашёл, сэр.", "state")
            return result("done", "Напоминание отменено." if count == 1 else f"Отменил напоминаний: {count}.", "state")
        if match.id == "reminder.create":
            raw = match.params.get("raw", "")
            when, what = parse_when(words_to_digits(raw), now)
            what = re.sub(r"^(?:о\s+том,?\s+что|что|чтобы|про|о)\s+", "", what).strip(" ,.")
            # Slot answers from a follow-up turn (dispatcher "needs_slot" contract).
            if match.params.get("when"):
                when = parse_when(words_to_digits(_norm(match.params["when"])), now)[0] or when
            if match.params.get("what"):
                what = str(match.params["what"]).strip(" ,.")
            if when is None:
                return ask_slot("when", "reminder.ask_when", "Когда напомнить, сэр?")
            if not what:
                return ask_slot("what", "reminder.ask_what", "О чём напомнить, сэр?")
            reminder = self.add(what, when, chat_id)
            return result("done", f"Хорошо, сэр, напомню {_spoken_time(when, now)}: {what}.", reminder_id=reminder.id)
        return result("error", "Не понял команду напоминаний.")

    # -- scheduler -------------------------------------------------------------
    def add_notifier(self, callback: Callable[[Reminder], None]) -> None:
        self._notifiers.append(callback)

    def fire_due(self) -> list[Reminder]:
        now = self.clock()
        fired = []
        with self._lock:
            items = self._load()
            for r in items:
                if not r.done and datetime.fromisoformat(r.due) <= now:
                    r.done = True
                    fired.append(r)
            if fired:
                self._save(items)
        for reminder in fired:
            for callback in list(self._notifiers):
                try:
                    callback(reminder)
                except Exception:
                    pass
        return fired

    def start_scheduler(self, interval: float = 5.0) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()

        def loop():
            while not self._stop.wait(interval):
                self.fire_due()

        self.fire_due()
        self._thread = threading.Thread(target=loop, name="jarvis-reminders", daemon=True)
        self._thread.start()

    def stop_scheduler(self) -> None:
        self._stop.set()


REMINDERS = ReminderService()
