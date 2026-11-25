"""Instant local answers about the current time and date (no model, no network)."""

from __future__ import annotations

import re
from datetime import datetime

MONTHS = ("января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа",
          "сентября", "октября", "ноября", "декабря")
WEEKDAYS = ("понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье")

TIME = re.compile(r"(?:сколько\s+(?:сейчас\s+)?(?:время|времени)|котор(?:ый|ом)\s+(?:сейчас\s+)?час\w*|"
                  r"(?:скажи|подскажи)\s+(?:который\s+час|время|сколько\s+времени)|"
                  r"какое\s+(?:сейчас\s+)?время|время\s+сколько|сколько\s+на\s+часах)")
DATE = re.compile(r"(?:какое\s+(?:сегодня|сейчас)\s+число|какое\s+число\s+сегодня|какая\s+(?:сегодня\s+)?дата|"
                  r"какой\s+сегодня\s+день|какой\s+(?:сегодня\s+)?день\s+недели|сегодняшн\w+\s+дат\w*)")


def _plural(n: int, one: str, few: str, many: str) -> str:
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def answer(text: str, now: datetime | None = None) -> str | None:
    g = " ".join(str(text or "").lower().replace("ё", "е").split())
    g = re.sub(r"^(?:джарвис|jarvis)[,.!?\s]+", "", g).strip(" ?!.")
    if not g:
        return None
    now = now or datetime.now()
    wants_time = bool(TIME.search(g))
    wants_date = bool(DATE.search(g))
    if not (wants_time or wants_date):
        return None
    parts = []
    if wants_time:
        hours, minutes = now.hour, now.minute
        parts.append(
            f"Сейчас {hours} {_plural(hours, 'час', 'часа', 'часов')}"
            + (f" {minutes} {_plural(minutes, 'минута', 'минуты', 'минут')}" if minutes else " ровно")
        )
    if wants_date:
        parts.append(f"сегодня {WEEKDAYS[now.weekday()]}, {now.day} {MONTHS[now.month - 1]} {now.year} года")
    sentence = ", ".join(parts)
    return sentence[0].upper() + sentence[1:] + ", сэр."
