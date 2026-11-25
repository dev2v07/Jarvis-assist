"""Lite / PRO editions, activation certificates and the cabinet client."""

from __future__ import annotations

import base64
import json
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from services import edition_service as ed
from services.cabinet_client import CabinetClient, CabinetError


def keypair():
    key = Ed25519PrivateKey.generate()
    private = key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return private, public


def certificate(private, edition="lite", machine=None, **extra):
    payload = {"p": "jarvis", "ed": edition, "id": "lic_1", "acc": "acc_1", "to": "Тест",
               "machine": machine or ed.machine_fingerprint(), "seats": 1, "iat": "2026-11-24T16:00:00Z",
               "iss": ed.ISSUER}
    payload.update(extra)
    return ed.sign_payload(payload, private)


class MemoryCredentials:
    def __init__(self):
        self.tokens = {}

    def read_access_token(self):
        return self.tokens.get("access")

    def read_refresh_token(self):
        return self.tokens.get("refresh")

    def write_tokens(self, access, refresh):
        self.tokens = {"access": access, "refresh": refresh}

    def clear(self):
        self.tokens = {}


class FakeResponse:
    def __init__(self, status, body):
        self.status_code = status
        self._body = body
        self.content = json.dumps(body).encode("utf-8")

    def json(self):
        return self._body


class FakeHttp:
    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def request(self, method, url, json=None, headers=None, timeout=None):
        path = urllib.parse.urlparse(url).path
        self.calls.append((method, path, json, headers))
        status, body = self.routes[(method, path)](json, headers)
        return FakeResponse(status, body)


class EditionTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.private, self.public = keypair()
        self.service = ed.EditionService(Path(self.tmp.name) / "license.json", public_key=self.public, frozen=True)
        ed.set_edition_service(self.service)

    def tearDown(self):
        ed.set_edition_service(None)
        self.tmp.cleanup()


class EditionServiceTests(EditionTestBase):
    def test_installed_build_without_activation_is_unactivated_lite(self):
        state = self.service.state()
        self.assertEqual(state.edition, ed.LITE)
        self.assertFalse(state.activated)
        self.assertFalse(self.service.allows("telegram"))
        self.assertTrue(self.service.allows("voice"))

    def test_source_run_defaults_to_pro_for_developers(self):
        service = ed.EditionService(Path(self.tmp.name) / "dev.json", public_key=self.public, frozen=False)
        with patch.dict("os.environ", {}, clear=False):
            import os
            os.environ.pop("JARVIS_EDITION", None)
            self.assertEqual(service.state().edition, ed.PRO)
        with patch.dict("os.environ", {"JARVIS_EDITION": "lite"}):
            self.assertEqual(service.refresh().edition, ed.LITE)

    def test_genuine_certificate_activates_its_edition(self):
        state = self.service.install_certificate(certificate(self.private, "pro"))
        self.assertTrue(state.activated)
        self.assertEqual(state.edition, ed.PRO)
        self.assertTrue(self.service.allows("knowledge_library"))
        # the stored activation survives a restart
        again = ed.EditionService(self.service.store_path, public_key=self.public, frozen=True)
        self.assertEqual(again.state().edition, ed.PRO)

    def test_forged_certificate_is_refused(self):
        other_private, _ = keypair()
        with self.assertRaises(ed.LicenseError):
            self.service.install_certificate(certificate(other_private, "pro"))
        tampered = certificate(self.private, "lite")
        body, signature = tampered[len(ed.KEY_PREFIX):].split(".")
        payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        payload["ed"] = "pro"
        forged_body = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")
        with self.assertRaises(ed.LicenseError):
            ed.verify_key(f"{ed.KEY_PREFIX}{forged_body}.{signature}", self.public)

    def test_certificate_for_another_pc_is_refused(self):
        with self.assertRaises(ed.LicenseError):
            self.service.install_certificate(certificate(self.private, "pro", machine="0" * 32))

    def test_copied_activation_file_does_not_work_on_another_pc(self):
        self.service.install_certificate(certificate(self.private, "pro"))
        with patch.object(ed, "machine_fingerprint", return_value="f" * 32):
            state = self.service.refresh()
        self.assertFalse(state.activated)
        self.assertIn("другом компьютере", state.message)

    def test_revoked_license_returns_to_activation(self):
        self.service.install_certificate(certificate(self.private, "lite"))
        state = self.service.mark_status("revoked")
        self.assertFalse(state.activated)

    def test_no_publisher_key_means_no_activation(self):
        service = ed.EditionService(Path(self.tmp.name) / "x.json", public_key=None, frozen=True)
        service._public_key = None
        with self.assertRaises(ed.LicenseError):
            service.install_certificate(certificate(self.private))

    def test_lite_default_model_matches_config(self):
        from config import OLLAMA_MODEL

        self.assertEqual(OLLAMA_MODEL, ed.LITE_DEFAULT_OLLAMA_MODEL)


class LiteGatingTests(EditionTestBase):
    def setUp(self):
        super().setUp()
        self.service.install_certificate(certificate(self.private, "lite"))

    def test_telegram_chat_is_pro(self):
        from services.telegram_service import TELEGRAM

        with patch("services.telegram_service.APP_CONTROL.open") as opened:
            result = TELEGRAM.open_chat("Том")
        opened.assert_not_called()
        self.assertEqual(result.status, "FAILED")
        self.assertIn("PRO", result.message)

    def test_browser_navigation_and_typing_are_pro_but_apps_are_not(self):
        from services.app_command_service import AppCommand, AppCommandService

        service = AppCommandService.__new__(AppCommandService)
        with patch("services.app_command_service.webbrowser.open") as browser:
            result = service.execute(AppCommand("open_site", target="youtube.com"))
        browser.assert_not_called()
        self.assertIn("PRO", result.message)
        self.assertIn("PRO", service.execute(AppCommand("type", text="привет")).message)
        with patch.object(AppCommandService, "_do_open", return_value="opened") as do_open:
            self.assertEqual(service.execute(AppCommand("open", target="steam")), "opened")
        do_open.assert_called_once()

    def test_voice_dictation_mode_is_pro(self):
        from services.voice_runtime import VoiceRuntime

        runtime = VoiceRuntime.__new__(VoiceRuntime)
        runtime._dictation_state = "IDLE"
        spoken = []
        runtime._speak_feedback = spoken.append
        with patch("services.text_input_service.TEXT_INPUT") as text_input:
            self.assertTrue(runtime._handle_dictation("включи диктовку"))
        text_input.active_target.assert_not_called()
        self.assertEqual(runtime._dictation_state, "IDLE")
        self.assertIn("PRO", spoken[-1])

    def test_lite_allows_cloud_and_freellmapi_but_not_experimental(self):
        # Owner decision 2026-11-25: own cloud key and FreeLLMAPI work in Lite.
        for provider in ("ollama", "freellmapi", "openai_compatible", "deepseek", "nvidia"):
            self.assertTrue(ed.provider_allowed(provider), provider)
        self.assertFalse(ed.provider_allowed("codex"))
        self.assertNotIn("llm_providers", ed.PRO_FEATURES)

    def test_knowledge_library_hidden_but_conversation_kept(self):
        class Library:
            def answer(self, query, history=None):
                return {"kind": query, "answer": "ответ"}

            def search(self, query, limit=20):
                return [{"kind": "guitar", "answer": "a"}, {"kind": "conversational", "answer": "b"}]

            def context_bundle(self, query, limit=6):
                return {"sources": self.search(query, limit)}

        library = Library()
        ed.gate_knowledge_service(library)
        self.assertIsNone(library.answer("guitar"))
        self.assertEqual(library.answer("conversational")["answer"], "ответ")
        self.assertEqual([row["kind"] for row in library.search("x")], ["conversational"])
        self.assertEqual([row["kind"] for row in library.context_bundle("x")["sources"]], ["conversational"])

    def test_knowledge_api_returns_403_in_lite(self):
        from fastapi import Depends, FastAPI
        from fastapi.testclient import TestClient

        from api.routers.edition import require_feature

        app = FastAPI()

        @app.get("/knowledge/search", dependencies=[Depends(require_feature("knowledge_library"))])
        def search():
            return {"ok": True}

        response = TestClient(app).get("/knowledge/search")
        self.assertEqual(response.status_code, 403)
        self.assertIn("PRO", response.json()["detail"])


class CabinetClientTests(EditionTestBase):
    def make_client(self, routes, browser=None):
        self.credentials = MemoryCredentials()
        self.http = FakeHttp(routes)
        return CabinetClient(self.service, self.credentials, self.http, "https://example.test",
                             open_browser=browser or (lambda url: True))

    def test_activation_binds_this_pc_and_installs_certificate(self):
        def activate(body, headers):
            self.assertEqual(headers["Authorization"], "Bearer access-1")
            self.assertEqual(body["machine_id"], ed.machine_fingerprint())
            return 200, {"certificate": certificate(self.private, "pro", machine=body["machine_id"])}

        client = self.make_client({("POST", "/api/v1/licenses/activate"): activate})
        self.credentials.write_tokens("access-1", "refresh-1")
        state = client.activate("JRV-AAAA-BBBB")
        self.assertTrue(state["activated"])
        self.assertEqual(state["edition"], "pro")

    def test_key_used_by_someone_else_shows_site_message(self):
        message = "Этот ключ уже активирован другим аккаунтом."
        client = self.make_client({("POST", "/api/v1/licenses/activate"): lambda b, h: (
            403, {"error": {"code": "key_owned_by_other_account", "message": message}})})
        self.credentials.write_tokens("a", "r")
        with self.assertRaises(CabinetError) as caught:
            client.activate("JRV-USED")
        self.assertEqual(caught.exception.message, message)
        self.assertFalse(self.service.state().activated)

    def test_activation_requires_sign_in(self):
        client = self.make_client({})
        with self.assertRaises(CabinetError) as caught:
            client.activate("JRV-1")
        self.assertEqual(caught.exception.code, "auth_required")

    def test_expired_access_token_is_refreshed_once(self):
        calls = {"n": 0}

        def activate(body, headers):
            calls["n"] += 1
            if headers["Authorization"] == "Bearer old":
                return 401, {"error": {"code": "auth", "message": "auth"}}
            return 200, {"certificate": certificate(self.private, "lite", machine=body["machine_id"])}

        client = self.make_client({
            ("POST", "/api/v1/licenses/activate"): activate,
            ("POST", "/api/v1/app/token"): lambda b, h: (200, {"access_token": "new", "refresh_token": "r2"}),
        })
        self.credentials.write_tokens("old", "r1")
        self.assertTrue(client.activate("JRV-1")["activated"])
        self.assertEqual(calls["n"], 2)

    def test_offline_status_check_keeps_activation(self):
        import requests

        client = self.make_client({})
        self.service.install_certificate(certificate(self.private, "lite"), license_id="lic_1")
        self.credentials.write_tokens("a", "r")

        def offline(*args, **kwargs):
            raise requests.ConnectionError("offline")

        self.http.request = offline
        state = client.check_status(force=True)
        self.assertTrue(state["activated"])

    def test_browser_login_round_trip(self):
        def browser(url):
            query = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
            self.assertEqual(query["provider"], "telegram")
            self.assertEqual(query["code_challenge_method"], "S256")
            back = query["redirect_uri"] + "?" + urllib.parse.urlencode({"code": "c1", "state": query["state"]})
            threading.Thread(target=lambda: urllib.request.urlopen(back, timeout=5).read(), daemon=True).start()
            return True

        def token(body, headers):
            self.assertEqual(body["grant_type"], "authorization_code")
            self.assertEqual(body["code"], "c1")
            return 200, {"access_token": "a", "refresh_token": "r", "account": {"name": "Иван"}}

        client = self.make_client({("POST", "/api/v1/app/token"): token}, browser)
        client.start_login("telegram")
        for _ in range(100):
            if client.login_state()["status"] != "waiting":
                break
            threading.Event().wait(0.05)
        state = client.login_state()
        self.assertEqual(state["status"], "signed_in", state)
        self.assertEqual(self.credentials.read_access_token(), "a")

    def test_email_password_login_stores_only_tokens(self):
        def token(body, headers):
            self.assertEqual(body["grant_type"], "password")
            self.assertEqual(body["email"], "ivan@mail.ru")
            return 200, {"access_token": "a", "refresh_token": "r", "account": {"name": "Иван"}}

        client = self.make_client({("POST", "/api/v1/app/token"): token})
        state = client.login_password("ivan@mail.ru", "secret-1")
        self.assertEqual(state["status"], "signed_in")
        self.assertEqual(self.credentials.tokens, {"access": "a", "refresh": "r"})
        self.assertNotIn("secret-1", json.dumps(state, ensure_ascii=False))

    def test_wrong_password_shows_site_message(self):
        client = self.make_client({("POST", "/api/v1/app/token"): lambda b, h: (
            401, {"error": {"code": "invalid_credentials", "message": "Неверная почта или пароль"}})})
        with self.assertRaises(CabinetError) as caught:
            client.login_password("ivan@mail.ru", "bad")
        self.assertEqual(caught.exception.message, "Неверная почта или пароль")
        self.assertEqual(self.credentials.tokens, {})

    def test_password_login_validates_input_before_calling_site(self):
        client = self.make_client({})
        with self.assertRaises(CabinetError):
            client.login_password("not-an-email", "x")
        self.assertEqual(self.http.calls, [])

    def test_unknown_provider_is_rejected(self):
        with self.assertRaises(CabinetError):
            self.make_client({}).start_login("vk")


class PublisherToolTests(unittest.TestCase):
    def test_init_refuses_private_key_inside_project(self):
        import importlib.util

        tool_path = Path(__file__).resolve().parents[2] / "packaging" / "license" / "jarvis_license.py"
        spec = importlib.util.spec_from_file_location("jarvis_license_tool", tool_path)
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        inside = Path(__file__).resolve().parents[2] / "should_not_exist_licensing"
        with patch.object(tool.PUBLIC_KEY_FILE.__class__, "write_text") as write:
            code = tool.main(["--home", str(inside), "init"])
        self.assertEqual(code, 2)
        write.assert_not_called()
        self.assertFalse(inside.exists())


if __name__ == "__main__":
    unittest.main()
