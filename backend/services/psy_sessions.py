"""Local memory of psychologist-mode sessions (never sent anywhere).

Record per session: date, mood_before, mood_after, topic, technique,
insight, homework (spec §4).  Used for {last_topic}/{last_homework}
templates and the «refer to a specialist» rule (mood_before <= 3 three
sessions in a row).  «Забудь наши сессии» deletes everything.
"""

from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

FIELDS = ("mood_before", "mood_after", "topic", "technique", "insight", "homework")
FORGET = re.compile(r"(?:забудь|удали|сотри)\s+(?:все\s+)?(?:наши\s+)?(?:сессии|разговоры\s+с\s+психологом)")


def _path() -> Path:
    try:
        from config import DATA_DIR

        return Path(DATA_DIR) / "psy_sessions.json"
    except Exception:  # noqa: BLE001
        return Path(__file__).resolve().parents[1] / "data" / "psy_sessions.json"


def mood_value(text) -> int | None:
    try:
        from services.reminder_service import words_to_digits

        match = re.search(r"\d+", words_to_digits(" ".join(str(text).lower().split())))
    except Exception:  # noqa: BLE001
        match = re.search(r"\d+", str(text))
    if not match:
        return None
    value = int(match.group())
    return value if 0 <= value <= 10 else None


class PsySessions:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else _path()
        self._lock = threading.Lock()

    def _read(self) -> list[dict]:
        try:
            return json.loads(self.path.read_text(encoding="utf-8")).get("sessions", [])
        except (OSError, ValueError, AttributeError):
            return []

    def _write(self, sessions: list[dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"version": 1, "sessions": sessions}, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def sessions(self) -> list[dict]:
        with self._lock:
            return self._read()

    def save(self, slots: dict) -> dict | None:
        record = {key: slots.get(key) for key in FIELDS if slots.get(key) not in (None, "")}
        if not record:
            return None
        for key in ("mood_before", "mood_after"):
            if key in record:
                record[key] = mood_value(record[key])
        record["date"] = time.strftime("%Y-%m-%d")
        with self._lock:
            sessions = self._read()
            sessions.append(record)
            self._write(sessions[-100:])
        return record

    def forget(self) -> int:
        with self._lock:
            count = len(self._read())
            self._write([])
            return count

    def template_values(self) -> dict:
        sessions = self.sessions()
        if not sessions:
            return {}
        last = sessions[-1]
        values = {f"last_{key}": value for key, value in last.items() if value not in (None, "")}
        values["sessions_count"] = len(sessions)
        return values

    def first_session(self) -> bool:
        return not self.sessions()

    def needs_referral(self) -> bool:
        moods = [item.get("mood_before") for item in self.sessions()[-3:]]
        return len(moods) == 3 and all(isinstance(mood, int) and mood <= 3 for mood in moods)


PSY_SESSIONS = PsySessions()
