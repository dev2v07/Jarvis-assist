"""Google Calendar for Jarvis: «что у меня сегодня», «добавь в календарь встречу завтра в 15».

Setup (once, by the owner): a Google Cloud "Desktop app" OAuth client JSON is
saved as ``<CONFIG_HOME>/google_calendar_client.json``; then «подключи Google
календарь» opens the Google consent page (scope: calendar.events).  Tokens are
stored only in ``<CONFIG_HOME>/google_calendar.dpapi`` (Windows DPAPI), never
in code or logs.  Uses the existing loopback PKCE client.

Contract: see services/command_contract.py.
"""

from __future__ import annotations

import json
import re
import threading
from datetime import datetime, timedelta
from pathlib import Path

import requests

from services.command_contract import CommandMatch, result
from services.reminder_service import parse_when, words_to_digits

TRIGGER_PHRASES = (
    "подключи google календарь", "подключи календарь",
    "что у меня сегодня", "что у меня завтра", "какие у меня планы на сегодня", "что в календаре",
    "добавь в календарь ...", "запиши в календарь ...", "создай встречу ...",
)

SCOPE = "https://www.googleapis.com/auth/calendar.events"
API = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
TOKEN_URL = "https://oauth2.googleapis.com/token"


def _norm(text: str) -> str:
    value = " ".join(str(text or "").lower().replace("ё", "е").split())
    return re.sub(r"^(?:джарвис|jarvis)[,.!?\s]+", "", value).strip(" .!?")


def _config_home() -> Path:
    try:
        from config import CONFIG_HOME

        return Path(CONFIG_HOME)
    except Exception:
        return Path.home() / ".jarvis"


class CalendarService:
    def __init__(self, home: Path | None = None, http=None, clock=datetime.now) -> None:
        self.home = Path(home) if home else _config_home()
        self.client_path = self.home / "google_calendar_client.json"
        self.token_path = self.home / "google_calendar.dpapi"
        self.http = http or requests.Session()
        self.clock = clock
        self._lock = threading.Lock()

    # -- credentials -------------------------------------------------------------
    def _client(self) -> dict | None:
        try:
            data = json.loads(self.client_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        data = data.get("installed") or data.get("web") or data
        return data if data.get("client_id") else None

    def _store(self):
        from account.infrastructure.dpapi_credentials import WindowsDPAPICredentialStore

        return WindowsDPAPICredentialStore(self.token_path)

    def connected(self) -> bool:
        try:
            return bool(self._store().read_refresh_token())
        except Exception:
            return False

    def connect(self) -> str:
        client = self._client()
        if client is None:
            return ("Сначала нужен ключ Google: сохраните файл клиента как "
                    f"{self.client_path.name} в папке настроек Jarvis. Инструкцию я прислал в чат.")
        from account.application.google_oauth import GoogleLoopbackOAuthClient, GoogleOAuthConfig

        oauth = GoogleLoopbackOAuthClient(GoogleOAuthConfig(
            client_id=client["client_id"], redirect_uri="http://127.0.0.1:53682/oauth/callback", scopes=(SCOPE,)))
        auth = oauth.authenticate()
        response = self.http.post(TOKEN_URL, data={
            "client_id": client["client_id"], "client_secret": client.get("client_secret", ""),
            "code": auth.code, "code_verifier": auth.code_verifier, "redirect_uri": auth.redirect_uri,
            "grant_type": "authorization_code"}, timeout=20)
        if not response.ok:
            return "Google не выдал доступ к календарю. Проверьте ключ и повторите."
        tokens = response.json()
        self._store().write_tokens(tokens.get("access_token", ""), tokens.get("refresh_token", ""))
        return "Google Календарь подключён, сэр."

    def _access_token(self) -> str | None:
        client = self._client()
        store = self._store()
        refresh = store.read_refresh_token()
        if not client or not refresh:
            return None
        response = self.http.post(TOKEN_URL, data={
            "client_id": client["client_id"], "client_secret": client.get("client_secret", ""),
            "refresh_token": refresh, "grant_type": "refresh_token"}, timeout=15)
        if not response.ok:
            return None
        access = response.json().get("access_token", "")
        store.write_tokens(access, refresh)
        return access

    # -- calendar operations -----------------------------------------------------
    def events(self, start: datetime, end: datetime) -> list[dict] | None:
        token = self._access_token()
        if not token:
            return None
        tz = datetime.now().astimezone().tzinfo
        response = self.http.get(API, headers={"Authorization": f"Bearer {token}"}, params={
            "timeMin": start.replace(tzinfo=tz).isoformat(), "timeMax": end.replace(tzinfo=tz).isoformat(),
            "singleEvents": "true", "orderBy": "startTime", "maxResults": "20"}, timeout=15)
        if not response.ok:
            return None
        return response.json().get("items", [])

    def add_event(self, title: str, when: datetime, minutes: int = 60) -> dict | None:
        token = self._access_token()
        if not token:
            return None
        tz = datetime.now().astimezone().tzinfo
        body = {"summary": title,
                "start": {"dateTime": when.replace(tzinfo=tz).isoformat()},
                "end": {"dateTime": (when + timedelta(minutes=minutes)).replace(tzinfo=tz).isoformat()}}
        response = self.http.post(API, headers={"Authorization": f"Bearer {token}"}, json=body, timeout=15)
        return response.json() if response.ok else None

    # -- contract --------------------------------------------------------------
    def parse(self, text: str, *, channel: str = "voice") -> CommandMatch | None:
        g = words_to_digits(_norm(text))
        if re.fullmatch(r"подключи\s+(?:google\s+|гугл\s+)?календарь", g):
            return CommandMatch("calendar.connect")
        match = re.fullmatch(r"(?:что\s+у\s+меня|какие\s+у\s+меня\s+(?:планы|дела|встречи))\s*(?:на\s+)?(сегодня|завтра)?"
                             r"|что\s+(?:в|по)\s+календар\w*(?:\s+на\s+(сегодня|завтра))?", g)
        if match:
            day = match.group(1) or match.group(2) or "сегодня"
            return CommandMatch("calendar.list", {"day": day})
        match = re.fullmatch(r"(?:добавь|запиши|поставь)\s+в\s+(?:google\s+|гугл\s+)?календарь\s+(.+)|создай\s+(?:встречу|событие)\s+(.+)", g)
        if match:
            return CommandMatch("calendar.add", {"raw": (match.group(1) or match.group(2)).strip()}, risk="state")
        return None

    def handle(self, match: CommandMatch, *, chat_id: str = "", channel: str = "voice") -> dict:
        try:
            from services.edition_service import feature_allowed

            if not feature_allowed("calendar"):
                from services.command_contract import PRO_ONLY_TEXT

                return result("not_available", PRO_ONLY_TEXT)
        except Exception:
            pass
        try:
            if match.id == "calendar.connect":
                return result("done", self.connect())
            if not self.connected():
                return result("not_available", "Google Календарь ещё не подключён. Скажите «подключи календарь».")
            now = self.clock()
            if match.id == "calendar.list":
                day = now.date() + (timedelta(days=1) if match.params.get("day") == "завтра" else timedelta())
                start = datetime(day.year, day.month, day.day)
                items = self.events(start, start + timedelta(days=1))
                if items is None:
                    return result("error", "Не удалось получить календарь, сэр.")
                if not items:
                    return result("done", f"На {match.params.get('day')} в календаре ничего нет, сэр.")
                parts = []
                for item in items[:5]:
                    begin = item.get("start", {}).get("dateTime")
                    time_text = begin[11:16] if begin else "весь день"
                    parts.append(f"{time_text} — {item.get('summary') or 'без названия'}")
                return result("done", f"На {match.params.get('day')}: " + "; ".join(parts) + ".")
            if match.id == "calendar.add":
                when, title = parse_when(match.params.get("raw", ""), now)
                title = title.strip(" ,.") or "Встреча"
                if when is None:
                    return result("done", "На какое время поставить, сэр? Например: завтра в 15.")
                if self.add_event(title, when) is None:
                    return result("error", "Не удалось добавить событие в календарь.")
                return result("done", f"Добавил в календарь: {title}, {when:%d.%m в %H:%M}.", "state")
        except Exception as error:
            return result("error", f"Календарь недоступен: {type(error).__name__}.")
        return result("error", "Не понял команду календаря.")


CALENDAR = CalendarService()
