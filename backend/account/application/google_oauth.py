from __future__ import annotations

import base64
import hashlib
import http.server
import os
from pathlib import Path
import secrets
import threading
import time
import urllib.parse
import webbrowser
from dataclasses import dataclass
from queue import Empty, Full, Queue

import requests


class GoogleOAuthError(RuntimeError):
    pass


class GoogleOAuthCancelled(GoogleOAuthError):
    pass


@dataclass(frozen=True)
class GoogleAuthorization:
    code: str
    code_verifier: str
    redirect_uri: str


@dataclass(frozen=True)
class GoogleOAuthConfig:
    client_id: str
    redirect_uri: str
    scopes: tuple[str, ...] = ("openid", "email", "profile")
    timeout_seconds: int = 180

    @classmethod
    def from_environment(cls) -> "GoogleOAuthConfig | None":
        # The desktop UI imports Account Layer before the legacy backend
        # configuration module. Read only the public Google settings here;
        # never load the whole dev.env because it also contains server-side
        # SMTP credentials.
        if not os.getenv("GOOGLE_CLIENT_ID") or os.getenv("GOOGLE_AUTH_ENABLED") is None:
            env_path = Path(__file__).resolve().parents[2] / "dev.env"
            try:
                for raw_line in env_path.read_text(encoding="utf-8").splitlines():
                    line = raw_line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    name, value = line.split("=", 1)
                    if name.strip() in {"GOOGLE_AUTH_ENABLED", "GOOGLE_CLIENT_ID", "GOOGLE_REDIRECT_URI"}:
                        os.environ.setdefault(name.strip(), value.strip().strip("\"'"))
            except (OSError, UnicodeError):
                pass
        enabled = os.getenv("GOOGLE_AUTH_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"}
        client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
        redirect_uri = os.getenv("GOOGLE_REDIRECT_URI", "http://127.0.0.1:8765/").strip()
        return cls(client_id, redirect_uri) if enabled and client_id else None


_CALLBACK_PAGE = """<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} — JARVIS</title>
<style>
:root{{--bg:#05080c;--ink:#eaf6ff;--muted:#8c9baa;--acc:{accent};--line:rgba(0,170,255,.22)}}
*{{box-sizing:border-box}}html,body{{height:100%;margin:0}}
body{{background:radial-gradient(1200px 700px at 50% 38%,rgba(0,170,255,.12),transparent 60%),var(--bg);color:var(--ink);
font-family:"Segoe UI Variable","Segoe UI",system-ui,sans-serif;display:grid;place-items:center;overflow:hidden}}
body:before{{content:"";position:fixed;inset:0;pointer-events:none;opacity:.35;
background:linear-gradient(rgba(0,170,255,.06) 1px,transparent 1px) 0 0/100% 32px,linear-gradient(90deg,rgba(0,170,255,.06) 1px,transparent 1px) 0 0/32px 100%;
mask:radial-gradient(circle at 50% 42%,#000 0,transparent 70%)}}
.card{{position:relative;width:min(440px,calc(100vw - 32px));padding:40px 32px 30px;text-align:center;border:1px solid var(--line);
border-radius:22px;background:linear-gradient(180deg,rgba(13,20,28,.88),rgba(7,10,14,.92));box-shadow:0 30px 80px rgba(0,0,0,.55),inset 0 1px 0 rgba(255,255,255,.05);
animation:in .6s cubic-bezier(.2,.8,.2,1) both}}
.hud{{width:132px;height:132px;margin:0 auto 22px;display:block}}
.r1{{transform-origin:66px 66px;animation:spin 9s linear infinite}}.r2{{transform-origin:66px 66px;animation:spin 14s linear infinite reverse}}
.mark{{stroke-dasharray:60;stroke-dashoffset:60;animation:draw .7s .35s ease-out forwards}}
.brand{{font-size:12px;letter-spacing:.42em;color:var(--acc);font-weight:600;margin-bottom:10px}}
h1{{margin:0 0 10px;font-size:26px;font-weight:600;letter-spacing:.01em}}
p{{margin:0 auto;max-width:330px;color:var(--muted);font-size:15px;line-height:1.55}}
.note{{margin-top:22px;font-size:12px;color:rgba(140,155,170,.75)}}
@keyframes spin{{to{{transform:rotate(360deg)}}}}@keyframes draw{{to{{stroke-dashoffset:0}}}}
@keyframes in{{from{{opacity:0;transform:translateY(14px) scale(.98)}}to{{opacity:1;transform:none}}}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}.mark{{stroke-dashoffset:0}}}}
</style></head><body>
<main class="card">
<svg class="hud" viewBox="0 0 132 132" fill="none" aria-hidden="true">
<circle cx="66" cy="66" r="62" stroke="var(--acc)" stroke-opacity=".14" stroke-width="1"/>
<g class="r1"><circle cx="66" cy="66" r="56" stroke="var(--acc)" stroke-width="2" stroke-dasharray="70 18 8 18" stroke-linecap="round" opacity=".85"/></g>
<g class="r2"><circle cx="66" cy="66" r="46" stroke="var(--acc)" stroke-width="1" stroke-dasharray="3 7" opacity=".55"/></g>
<circle cx="66" cy="66" r="34" fill="var(--acc)" fill-opacity=".08" stroke="var(--acc)" stroke-opacity=".5"/>
<path class="mark" d="{mark}" stroke="var(--acc)" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>
</svg>
<div class="brand">JARVIS</div>
<h1>{title}</h1>
<p>{text}</p>
<div class="note" id="note">{note}</div>
</main>
<script>{script}</script>
</body></html>"""

_MARK_OK = "M52 67l10 10 19-21"
_MARK_ERR = "M55 55l22 22M77 55L55 77"


def callback_page(params: dict[str, str]) -> bytes:
    """Branded page shown in the browser after the site sends the person back to Jarvis."""
    import html

    error = params.get("error", "")
    if params.get("code") and not error:
        title, text, accent, mark = "Вход выполнен", "Вернитесь в JARVIS — приложение уже получило данные входа.", "#00aaff", _MARK_OK
        note = "Эту вкладку можно закрыть."
        script = ("setTimeout(function(){try{window.close()}catch(e){}"
                  "setTimeout(function(){document.getElementById('note').textContent='Эту вкладку можно закрыть.'},300)},2500);")
    elif error in {"access_denied", "cancelled"}:
        title, text, accent, mark = "Вход отменён", "Чтобы продолжить, вернитесь в JARVIS и нажмите «Войти» ещё раз.", "#f5a524", _MARK_ERR
        note, script = "Эту вкладку можно закрыть.", ""
    else:
        detail = params.get("error_description") or "Сайт не подтвердил вход."
        title, text, accent, mark = "Вход не выполнен", html.escape(detail) + " Вернитесь в JARVIS и попробуйте ещё раз.", "#ff6b5b", _MARK_ERR
        note, script = "Эту вкладку можно закрыть.", ""
    return _CALLBACK_PAGE.format(title=title, text=text, accent=accent, mark=mark, note=note, script=script).encode("utf-8")


class _CallbackHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path not in {"", "/", "/oauth/callback"}:
            self.send_error(404)
            return
        params = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
        result = {key: values[0] for key, values in params.items()}
        try:
            # only the first answer counts; a page reload must not block this thread
            self.server.result_queue.put_nowait(result)
        except Full:
            pass
        done_url = getattr(self.server, "done_url", "")
        if done_url:
            # the "signed in" page lives on the site's domain: the browser leaves
            # 127.0.0.1 at once, so the one-time code does not stay on screen
            error = str(result.get("error") or "")
            target = done_url + ("?" + urllib.parse.urlencode({"error": error[:40]}) if error else "")
            self.send_response(303)
            self.send_header("Location", target)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        body = callback_page(result)
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args) -> None:
        return


class _CallbackServer(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, handler):
        super().__init__(address, handler)
        self.result_queue: Queue[dict[str, str]] = Queue(maxsize=1)
        # optional https page to send the browser to after the callback (site sign-in)
        self.done_url = ""


class GoogleLoopbackOAuthClient:
    def __init__(self, config: GoogleOAuthConfig, http_session: requests.Session | None = None) -> None:
        self.config = config
        self.http = http_session or requests.Session()

    def authenticate(self) -> str:
        parsed_redirect = urllib.parse.urlparse(self.config.redirect_uri)
        if parsed_redirect.scheme != "http" or parsed_redirect.hostname not in {"127.0.0.1", "localhost"} or parsed_redirect.path not in {"", "/", "/oauth/callback"}:
            raise GoogleOAuthError("Google desktop redirect must be a loopback HTTP URI")
        if not parsed_redirect.port:
            raise GoogleOAuthError("Google desktop redirect must specify a fixed port")
        state = secrets.token_urlsafe(32)
        verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode("ascii")
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
        server = None
        try:
            server = _CallbackServer((parsed_redirect.hostname, parsed_redirect.port), _CallbackHandler)
        except OSError:
            # A stale or unrelated local process may already own the
            # configured port. Desktop OAuth permits a dynamically selected
            # loopback port; keep the listener local and use the actual port
            # consistently for both authorization and token exchange.
            server = _CallbackServer((parsed_redirect.hostname, 0), _CallbackHandler)
        actual_port = int(server.server_address[1])
        effective_redirect_uri = parsed_redirect._replace(
            netloc=f"{parsed_redirect.hostname}:{actual_port}"
        ).geturl()
        params = {
            "client_id": self.config.client_id,
            "redirect_uri": effective_redirect_uri,
            "response_type": "code",
            "scope": " ".join(self.config.scopes),
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "access_type": "offline",
        }
        thread = threading.Thread(target=server.serve_forever, name="jarvis-google-loopback", daemon=True)
        thread.start()
        try:
            url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(params)
            if not webbrowser.open(url):
                raise GoogleOAuthError("Could not open the system browser")
            try:
                result = server.result_queue.get(timeout=self.config.timeout_seconds)
            except Empty as exc:
                raise GoogleOAuthError("Google authorization timed out") from exc
            if result.get("error"):
                if result["error"] == "access_denied":
                    raise GoogleOAuthCancelled("Google authorization was cancelled")
                raise GoogleOAuthError("Google authorization failed")
            if not secrets.compare_digest(result.get("state", ""), state):
                raise GoogleOAuthError("Google OAuth state validation failed")
            code = result.get("code")
            if not code:
                raise GoogleOAuthError("Google authorization code is missing")
            return GoogleAuthorization(code=code, code_verifier=verifier, redirect_uri=effective_redirect_uri)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

