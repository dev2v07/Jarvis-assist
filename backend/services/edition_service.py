"""Jarvis product editions (Lite / PRO) and offline license keys.

The site (jarvis-assist.pro) sells two one-time editions:

* **Lite** - voice, Windows control, chat, AI agents, HUD and a light local
  model (Ollama only).  One PC.
* **PRO** - everything in Lite plus the Knowledge Library, Telegram,
  browser commands, dictation into any window, extended file security and
  any LLM provider.  Two PCs.

One installer serves both editions; the activation decides which one is
active.  Activation is online (docs/account/api/JARVIS_APP_ACTIVATION_API.md):
the customer signs in to the cabinet with Google or Telegram, enters the key
from the purchase e-mail, and the site binds the key to the account and this
PC, refusing a key already used elsewhere.  The site answers with an
*activation certificate*: a small JSON payload signed with the publisher's
Ed25519 private key (kept on the server, never shipped).  The application
contains only the matching *public* key, so a certificate cannot be forged,
and it names this PC's machine id, so it cannot be copied to another PC.
After activation Jarvis works offline with the stored certificate.

Edition resolution order:

1. a valid certificate for this PC -> its edition;
2. a source (non-frozen) run -> ``JARVIS_EDITION`` or ``pro`` so developer
   runs and the test-suite keep every feature;
3. an installed build without a certificate -> ``lite`` with
   ``activated = False``; the UI shows the mandatory activation screen.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import platform
import sys
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

LITE = "lite"
PRO = "pro"
EDITIONS = (LITE, PRO)

# Light local model for Lite and weak PCs (8 GB RAM, RX 570 class GPU).
LITE_DEFAULT_OLLAMA_MODEL = "qwen3:4b"

KEY_PREFIX = "JARVIS-"
ISSUER = "Tandem Marketing"

# Feature id -> human label.  Everything not listed here is available in
# every edition (voice, Windows control, chat, agents, HUD, Game Mode ...).
PRO_FEATURES: dict[str, str] = {
    "knowledge_library": "Библиотека знаний",
    "telegram": "Управление Telegram",
    "browser": "Команды браузера",
    "dictation": "Диктовка в любое окно",
}

# Owner decision 2026-11-25: Lite may use the local model, FreeLLMAPI and any
# cloud provider with the user's own key (the owner's key is never bundled).
# Experimental agent providers (codex/claude stubs) stay out of Lite.
LITE_PROVIDERS = frozenset({
    "ollama", "freellmapi", "openai", "openai_compatible", "deepseek", "nvidia",
})

# Knowledge kinds that belong to the PRO Knowledge Library.  Conversational
# instant answers (voice_responses), contextual follow-ups and jokes stay in
# Lite: they are part of the voice assistant itself.
LIBRARY_KINDS = frozenset({
    "guitar", "literature", "psychology", "mixing", "daw", "voice_production",
    "music_production", "music_production_lesson", "external_music_reference",
    "programming_lesson", "offline_knowledge", "local_music", "music",
    "music_reference", "plugin", "audio_lesson", "programming", "encyclopedia",
})

# Publisher public key (raw Ed25519, base64).  Replaced by
# tools/license/jarvis_license.py init; empty means "no publisher key yet",
# in which case no key can be activated.
PUBLIC_KEY_FILE = Path(__file__).with_name("license_public_key.txt")


def pro_message(feature: str) -> str:
    label = PRO_FEATURES.get(feature, "Эта функция")
    return f"{label} доступна в Jarvis PRO. Обновить Lite до PRO можно на jarvis-assist.pro."


class LicenseError(ValueError):
    """A key that is malformed, forged or not for this product."""


@dataclass
class EditionState:
    edition: str
    activated: bool
    source: str  # "license" | "developer" | "unlicensed"
    license_id: str = ""
    licensee: str = ""
    seats: int = 0
    issued: str = ""
    message: str = ""
    features: dict[str, bool] = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {
            "edition": self.edition,
            "edition_label": "PRO" if self.edition == PRO else "Lite",
            "activated": self.activated,
            "source": self.source,
            "license_id": self.license_id,
            "licensee": self.licensee,
            "seats": self.seats,
            "issued": self.issued,
            "message": self.message,
            "features": dict(self.features),
            "pro_features": dict(PRO_FEATURES),
            "lite_default_model": LITE_DEFAULT_OLLAMA_MODEL,
        }


def _b64d(value: str) -> bytes:
    value = value.strip()
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _b64e(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def machine_fingerprint() -> str:
    """Stable, non-reversible id of this Windows PC (no personal data)."""
    parts = [platform.node(), str(uuid.getnode())]
    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography") as key:
                parts.append(str(winreg.QueryValueEx(key, "MachineGuid")[0]))
        except Exception:
            pass
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:32]


def load_public_key(path: Path | None = None) -> bytes | None:
    path = path or PUBLIC_KEY_FILE
    try:
        text = "".join(
            line.strip() for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        )
    except OSError:
        return None
    if not text:
        return None
    try:
        raw = base64.b64decode(text)
    except Exception:
        return None
    return raw if len(raw) == 32 else None


def sign_payload(payload: dict, private_key_raw: bytes) -> str:
    """Issue a key (used by the publisher tool and by tests)."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    body = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    signature = Ed25519PrivateKey.from_private_bytes(private_key_raw).sign(body)
    return f"{KEY_PREFIX}{_b64e(body)}.{_b64e(signature)}"


def verify_key(key: str, public_key_raw: bytes | None) -> dict:
    """Return the payload of a genuine activation certificate or raise LicenseError."""
    if public_key_raw is None:
        raise LicenseError("В этой сборке нет ключа издателя: активация недоступна.")
    text = "".join(str(key or "").split())
    if not text.upper().startswith(KEY_PREFIX):
        raise LicenseError("Это не сертификат активации Jarvis.")
    text = text[len(KEY_PREFIX):]
    try:
        body_part, signature_part = text.split(".", 1)
        body, signature = _b64d(body_part), _b64d(signature_part)
    except Exception as error:
        raise LicenseError("Сертификат активации повреждён.") from error
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except Exception as error:  # pragma: no cover - dependency missing in build
        raise LicenseError("Проверка ключа недоступна: нет модуля cryptography.") from error
    try:
        Ed25519PublicKey.from_public_bytes(public_key_raw).verify(signature, body)
    except InvalidSignature as error:
        raise LicenseError("Сертификат активации недействителен.") from error
    try:
        payload = json.loads(body.decode("utf-8"))
    except Exception as error:
        raise LicenseError("Сертификат активации повреждён.") from error
    if not isinstance(payload, dict) or payload.get("p") != "jarvis":
        raise LicenseError("Сертификат выпущен не для Jarvis.")
    if payload.get("ed") not in EDITIONS:
        raise LicenseError("В сертификате указана неизвестная редакция.")
    return payload


class EditionService:
    def __init__(self, store_path: Path | None = None, public_key: bytes | None = None,
                 frozen: bool | None = None) -> None:
        if store_path is None:
            from config import CONFIG_HOME

            store_path = Path(CONFIG_HOME) / "license.json"
        self.store_path = Path(store_path)
        self._public_key = public_key if public_key is not None else load_public_key()
        if frozen is None:
            # JARVIS_REQUIRE_ACTIVATION=1 makes a source run behave like an
            # installed build (activation screen, Lite until activated), for
            # testing the real sign-in and activation against the site.
            frozen = bool(getattr(sys, "frozen", False)) or os.getenv("JARVIS_REQUIRE_ACTIVATION", "") == "1"
        self._frozen = bool(frozen)
        self._lock = threading.Lock()
        self._cached: EditionState | None = None

    # -- state ---------------------------------------------------------
    def _read_store(self) -> dict:
        try:
            data = json.loads(self.store_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _resolve(self) -> EditionState:
        stored = self._read_store()
        message = ""
        certificate = stored.get("certificate") or stored.get("key")
        if certificate:
            try:
                payload = verify_key(certificate, self._public_key)
                if str(payload.get("machine") or stored.get("machine") or "") != machine_fingerprint():
                    raise LicenseError("Активация сделана на другом компьютере. Активируйте Jarvis ещё раз.")
                if stored.get("status") in {"revoked", "moved"}:
                    raise LicenseError("Лицензия отозвана или перенесена на другой ПК. Активируйте Jarvis ещё раз.")
                return self._state(payload["ed"], True, "license", payload=payload)
            except LicenseError as error:
                message = str(error)
        if not self._frozen:
            requested = str(os.getenv("JARVIS_EDITION", PRO) or PRO).strip().lower()
            return self._state(requested if requested in EDITIONS else PRO, True, "developer", message=message)
        return self._state(LITE, False, "unlicensed",
                           message=message or "Jarvis не активирован. Войдите и введите ключ из письма после покупки.")

    @staticmethod
    def _state(edition: str, activated: bool, source: str, *, payload: dict | None = None,
               message: str = "") -> EditionState:
        payload = payload or {}
        return EditionState(
            edition=edition,
            activated=activated,
            source=source,
            license_id=str(payload.get("id", "")),
            licensee=str(payload.get("to", "")),
            seats=int(payload.get("seats", 0) or 0),
            issued=str(payload.get("iat", "")),
            message=message,
            features={name: edition == PRO for name in PRO_FEATURES},
        )

    def state(self) -> EditionState:
        with self._lock:
            if self._cached is None:
                self._cached = self._resolve()
            return self._cached

    def refresh(self) -> EditionState:
        with self._lock:
            self._cached = None
        return self.state()

    @property
    def edition(self) -> str:
        return self.state().edition

    def is_pro(self) -> bool:
        return self.edition == PRO

    def allows(self, feature: str) -> bool:
        if feature not in PRO_FEATURES:
            return True
        return self.is_pro()

    def allows_provider(self, provider: str) -> bool:
        provider = str(provider or "").strip().lower().replace("-", "_")
        return self.is_pro() or provider in LITE_PROVIDERS

    # -- activation ----------------------------------------------------
    def install_certificate(self, certificate: str, *, license_id: str = "", account: dict | None = None) -> EditionState:
        """Verify and store a certificate issued by the cabinet for this PC."""
        payload = verify_key(certificate, self._public_key)
        if str(payload.get("machine") or "") != machine_fingerprint():
            raise LicenseError("Сертификат активации выписан для другого компьютера.")
        self._write_store({
            "certificate": "".join(str(certificate).split()),
            "license_id": license_id or str(payload.get("id", "")),
            "account": dict(account or {}),
            "machine": machine_fingerprint(),
            "activated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "edition": payload["ed"],
            "status": "active",
            "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        })
        return self.refresh()

    def mark_status(self, status: str, certificate: str = "") -> EditionState:
        """Apply a cabinet status answer (active / revoked / moved)."""
        if certificate:
            stored = self._read_store()
            return self.install_certificate(certificate, license_id=str(stored.get("license_id", "")),
                                            account=stored.get("account") or {})
        stored = self._read_store()
        if stored:
            stored["status"] = status
            stored["checked_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            self._write_store(stored)
        return self.refresh()

    def stored_activation(self) -> dict:
        stored = self._read_store()
        stored.pop("certificate", None)
        stored.pop("key", None)
        return stored

    def clear(self) -> EditionState:
        try:
            self.store_path.unlink()
        except FileNotFoundError:
            pass
        return self.refresh()

    def _write_store(self, record: dict) -> None:
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.store_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.store_path)


_SERVICE: EditionService | None = None
_SERVICE_LOCK = threading.Lock()


def get_edition_service() -> EditionService:
    global _SERVICE
    with _SERVICE_LOCK:
        if _SERVICE is None:
            _SERVICE = EditionService()
        return _SERVICE


def set_edition_service(service: EditionService | None) -> None:
    """Test hook: install a specific service (None resets to default)."""
    global _SERVICE
    with _SERVICE_LOCK:
        _SERVICE = service


def feature_allowed(feature: str) -> bool:
    try:
        return get_edition_service().allows(feature)
    except Exception:  # never let licensing crash a command path
        return True


def provider_allowed(provider: str) -> bool:
    try:
        return get_edition_service().allows_provider(provider)
    except Exception:
        return True


def gate_knowledge_service(service) -> None:
    """Hide PRO Knowledge Library cards from a KnowledgeSearchService in Lite.

    Wraps the instance methods instead of editing the service, so the
    library code stays edition-agnostic.  ``context_bundle`` and ``answer``
    call ``self.search`` internally and therefore see the filtered rows.
    Conversational answers, contextual follow-ups and jokes survive.
    """
    if service is None or getattr(service, "_edition_gated", False):
        return
    original_answer = service.answer
    original_search = service.search

    def is_library(row) -> bool:
        if not isinstance(row, dict):
            return False
        kind = str(row.get("kind") or "")
        canonical = str(row.get("canonical_id") or row.get("id") or "")
        return kind in LIBRARY_KINDS or canonical.startswith(("knowledge3:", "offline_knowledge:", "encyclopedia"))

    def answer(query, history=None):
        result = original_answer(query, history)
        if result is not None and not feature_allowed("knowledge_library") and is_library(result):
            return None
        return result

    def search(query, limit=20):
        rows = original_search(query, limit)
        if feature_allowed("knowledge_library"):
            return rows
        return [row for row in rows if not is_library(row)]

    service.answer = answer
    service.search = search
    service._edition_gated = True
