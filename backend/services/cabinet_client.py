"""Client for the jarvis-assist.pro personal cabinet: sign-in and activation.

Contract: docs/account/api/JARVIS_APP_ACTIVATION_API.md.

* Sign-in happens on the site in the default browser (Google or Telegram);
  the site redirects back to a loopback listener with a one-time code that
  is exchanged (PKCE) for app tokens.  Tokens are kept with Windows DPAPI.
* Activation sends the key and this PC's machine id; the site binds the key
  to the account and PC and returns a signed certificate that
  EditionService verifies and stores.
* Nothing here pretends success: every failure is reported with the site's
  own Russian message or a clear offline message.
"""

from __future__ import annotations

import base64
import hashlib
import logging
import os
import platform
import secrets
import threading
import time
import urllib.parse
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path
from queue import Empty
from typing import Any

import requests

from services.edition_service import EditionService, LicenseError, get_edition_service, machine_fingerprint
from version import APP_VERSION

logger = logging.getLogger("jarvis.cabinet")

DEFAULT_CABINET_URL = "https://jarvis-assist.pro"
PROVIDERS = ("google", "telegram")
LOGIN_TIMEOUT_SECONDS = 300
STATUS_CHECK_INTERVAL_SECONDS = 24 * 3600


class CabinetError(RuntimeError):
    def __init__(self, code: str, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def cabinet_url() -> str:
    return str(os.getenv("JARVIS_CABINET_URL", "") or DEFAULT_CABINET_URL).strip().rstrip("/")


@dataclass
class LoginState:
    status: str = "idle"  # idle | waiting | signed_in | failed | cancelled
    provider: str = ""
    message: str = ""
    account: dict = field(default_factory=dict)
    started_at: float = 0.0

    def as_dict(self) -> dict:
        return {"status": self.status, "provider": self.provider, "message": self.message,
                "account": dict(self.account)}


class CabinetClient:
    def __init__(self, edition: EditionService | None = None, credential_store=None,
                 http: requests.Session | None = None, base_url: str | None = None,
                 open_browser=webbrowser.open, timeout: float = 15.0) -> None:
        self.edition = edition or get_edition_service()
        if credential_store is None:
            from config import CONFIG_HOME
            from account.infrastructure.dpapi_credentials import WindowsDPAPICredentialStore

            credential_store = WindowsDPAPICredentialStore(Path(CONFIG_HOME) / "cabinet_session.bin")
        self.credentials = credential_store
        self.http = http or requests.Session()
        self.base_url = (base_url or cabinet_url()).rstrip("/")
        self.open_browser = open_browser
        self.timeout = timeout
        self._login = LoginState()
        self._lock = threading.Lock()
        self._account: dict = {}

    # -- HTTP ----------------------------------------------------------
    def _request(self, method: str, path: str, payload: dict | None = None, *, auth: bool = False,
                 retry_auth: bool = True) -> dict:
        headers = {"Accept": "application/json", "User-Agent": f"JarvisAssist/{APP_VERSION}"}
        if auth:
            token = self._read_access()
            if not token:
                raise CabinetError("auth_required", "Войдите в личный кабинет через Google или Telegram.")
            headers["Authorization"] = f"Bearer {token}"
        try:
            response = self.http.request(method, f"{self.base_url}{path}", json=payload, headers=headers,
                                         timeout=self.timeout)
        except requests.RequestException as error:
            raise CabinetError("offline", "Нет связи с сайтом jarvis-assist.pro. Проверьте интернет и попробуйте ещё раз.") from error
        if response.status_code == 401 and auth and retry_auth and self._refresh():
            return self._request(method, path, payload, auth=auth, retry_auth=False)
        try:
            body = response.json() if response.content else {}
        except ValueError:
            body = {}
        if 200 <= response.status_code < 300:
            return body if isinstance(body, dict) else {}
        error = body.get("error") if isinstance(body, dict) else None
        if isinstance(error, dict):
            raise CabinetError(str(error.get("code") or "server_error"),
                               str(error.get("message") or "Сайт отклонил запрос."), response.status_code)
        if isinstance(error, str) and error:
            raise CabinetError("server_error", error, response.status_code)
        raise CabinetError("server_error", f"Сайт ответил ошибкой {response.status_code}.", response.status_code)

    def _read_access(self) -> str | None:
        try:
            return self.credentials.read_access_token()
        except Exception:
            return None

    def _refresh(self) -> bool:
        try:
            refresh = self.credentials.read_refresh_token()
        except Exception:
            refresh = None
        if not refresh:
            return False
        try:
            data = self._request("POST", "/api/v1/app/token",
                                 {"grant_type": "refresh_token", "refresh_token": refresh}, retry_auth=False)
            self._store_tokens(data)
            return True
        except CabinetError:
            return False

    def _store_tokens(self, data: dict) -> None:
        access, refresh = data.get("access_token"), data.get("refresh_token")
        if not access or not refresh:
            raise CabinetError("bad_response", "Сайт не вернул данные входа.")
        self.credentials.write_tokens(str(access), str(refresh))
        if isinstance(data.get("account"), dict):
            self._account = dict(data["account"])

    # -- sign-in -------------------------------------------------------
    def signed_in(self) -> bool:
        return bool(self._read_access())

    def login_state(self) -> dict:
        with self._lock:
            state = self._login.as_dict()
        if state["status"] == "idle" and self.signed_in():
            state["status"] = "signed_in"
            state["account"] = dict(self._account)
        if state["status"] == "signed_in" and not state.get("account"):
            # after a restart the session lives on (DPAPI tokens); the account
            # that activated this PC is stored with the activation
            try:
                state["account"] = dict(self.edition.stored_activation().get("account") or {})
            except Exception:
                pass
        return state

    def start_login(self, provider: str) -> dict:
        provider = str(provider or "").strip().lower()
        if provider not in PROVIDERS:
            raise CabinetError("bad_provider", "Выберите вход через Google или Telegram.")
        with self._lock:
            if self._login.status == "waiting" and time.monotonic() - self._login.started_at < LOGIN_TIMEOUT_SECONDS:
                return self._login.as_dict()
            self._login = LoginState("waiting", provider, "Завершите вход в открывшемся браузере.",
                                     started_at=time.monotonic())
        thread = threading.Thread(target=self._login_flow, args=(provider,), name="jarvis-cabinet-login", daemon=True)
        thread.start()
        return self.login_state()

    def _finish(self, status: str, message: str, account: dict | None = None) -> None:
        with self._lock:
            self._login.status = status
            self._login.message = message
            self._login.account = dict(account or {})

    def _login_flow(self, provider: str) -> None:
        from account.application.google_oauth import _CallbackHandler, _CallbackServer

        server = None
        thread = None
        try:
            server = _CallbackServer(("127.0.0.1", 0), _CallbackHandler)
            # «Вход выполнен» показывает сайт на своём домене, а не 127.0.0.1
            server.done_url = f"{self.base_url}/app/login/done"
            redirect_uri = f"http://127.0.0.1:{int(server.server_address[1])}/oauth/callback"
            state = secrets.token_urlsafe(32)
            verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode("ascii")
            challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
            thread = threading.Thread(target=server.serve_forever, name="jarvis-cabinet-loopback", daemon=True)
            thread.start()
            query = urllib.parse.urlencode({
                "provider": provider, "redirect_uri": redirect_uri, "state": state,
                "code_challenge": challenge, "code_challenge_method": "S256", "app_version": APP_VERSION,
            })
            if not self.open_browser(f"{self.base_url}/app/login?{query}"):
                self._finish("failed", "Не удалось открыть браузер для входа.")
                return
            try:
                result = server.result_queue.get(timeout=LOGIN_TIMEOUT_SECONDS)
            except Empty:
                self._finish("failed", "Вход не завершён за 5 минут. Попробуйте ещё раз.")
                return
            if not secrets.compare_digest(str(result.get("state", "")), state):
                self._finish("failed", "Ответ сайта не прошёл проверку. Попробуйте войти ещё раз.")
                return
            if result.get("error"):
                cancelled = result["error"] in {"access_denied", "cancelled"}
                self._finish("cancelled" if cancelled else "failed",
                             result.get("error_description") or ("Вход отменён." if cancelled else "Вход не выполнен."))
                return
            data = self._request("POST", "/api/v1/app/token", {
                "grant_type": "authorization_code", "code": result.get("code", ""),
                "code_verifier": verifier, "redirect_uri": redirect_uri,
            })
            self._store_tokens(data)
            account = data.get("account") if isinstance(data.get("account"), dict) else {}
            name = account.get("name") or account.get("email") or ""
            self._finish("signed_in", f"Вы вошли{(' как ' + name) if name else ''}.", account)
        except CabinetError as error:
            self._finish("failed", error.message)
        except Exception as error:  # pragma: no cover - defensive
            logger.exception("cabinet.login_failed")
            self._finish("failed", f"Вход не выполнен: {type(error).__name__}.")
        finally:
            if server is not None:
                server.shutdown()
                server.server_close()
            if thread is not None:
                thread.join(timeout=2)

    def login_password(self, email: str, password: str) -> dict:
        """E-mail + password sign-in for site accounts without Google/Telegram.

        The password goes only to the site over HTTPS and is never stored;
        only the returned app tokens are kept (DPAPI).
        """
        email = str(email or "").strip()
        if "@" not in email or not password:
            raise CabinetError("credentials_required", "Введите почту и пароль от личного кабинета.")
        data = self._request("POST", "/api/v1/app/token", {
            "grant_type": "password", "email": email, "password": str(password),
            "device_name": platform.node()[:64], "app_version": APP_VERSION,
        })
        self._store_tokens(data)
        account = data.get("account") if isinstance(data.get("account"), dict) else {}
        if "*" in str(account.get("email") or "") or not account.get("email"):
            # the site masks e-mails; the user just typed the real one
            account = dict(account, email=email)
            self._account = account
        name = account.get("name") or account.get("email") or email
        self._finish("signed_in", f"Вы вошли как {name}.", account)
        with self._lock:
            self._login.provider = "password"
        return self.login_state()

    def logout(self) -> None:
        try:
            self._request("POST", "/api/v1/app/logout", auth=True, retry_auth=False)
        except CabinetError:
            pass
        try:
            self.credentials.clear()
        except Exception:
            pass
        with self._lock:
            self._login = LoginState()
            self._account = {}

    # -- activation ----------------------------------------------------
    def activate(self, key: str) -> dict:
        key = " ".join(str(key or "").split()).strip()
        if not key:
            raise CabinetError("key_required", "Введите ключ активации из письма.")
        data = self._request("POST", "/api/v1/licenses/activate", {
            "key": key, "machine_id": machine_fingerprint(),
            "machine_name": platform.node()[:64], "app_version": APP_VERSION,
        }, auth=True)
        certificate = str(data.get("certificate") or "")
        try:
            state = self.edition.install_certificate(certificate, account=self._account)
        except LicenseError as error:
            raise CabinetError("bad_certificate", str(error)) from error
        return state.as_dict()

    def check_status(self, force: bool = False) -> dict:
        """Daily online re-check; offline keeps the stored certificate."""
        stored = self.edition.stored_activation()
        license_id = stored.get("license_id")
        if not license_id:
            return self.edition.state().as_dict()
        checked = str(stored.get("checked_at") or "")
        if not force and checked:
            try:
                age = time.time() - time.mktime(time.strptime(checked, "%Y-%m-%dT%H:%M:%S"))
                if age < STATUS_CHECK_INTERVAL_SECONDS:
                    return self.edition.state().as_dict()
            except ValueError:
                pass
        try:
            data = self._request("POST", "/api/v1/licenses/status",
                                 {"license_id": license_id, "machine_id": machine_fingerprint()}, auth=True)
        except CabinetError as error:
            if error.code in {"offline", "auth_required"} or error.status >= 500:
                return self.edition.state().as_dict()
            raise
        status = str(data.get("status") or "active")
        try:
            return self.edition.mark_status(status, str(data.get("certificate") or "")).as_dict()
        except LicenseError:
            return self.edition.mark_status(status).as_dict()


_CLIENT: CabinetClient | None = None
_CLIENT_LOCK = threading.Lock()


def get_cabinet_client() -> CabinetClient:
    global _CLIENT
    with _CLIENT_LOCK:
        if _CLIENT is None:
            _CLIENT = CabinetClient()
        return _CLIENT


def set_cabinet_client(client: CabinetClient | None) -> None:
    global _CLIENT
    with _CLIENT_LOCK:
        _CLIENT = client
