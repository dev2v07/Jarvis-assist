from __future__ import annotations

from typing import Any

from config import (
    API_PORT,
    OLLAMA_BASE_URL,
    OLLAMA_MODEL,
    OPENAI_API_KEY,
    OPENAI_BASE_URL,
    OPENAI_MODEL,
    LLM_PROVIDER,
    LLM_REQUEST_TIMEOUT,
    LLM_MAX_RETRIES,
    NETWORK_REQUEST_TIMEOUT,
    NETWORK_MAX_RETRIES,
    CONFIG_HOME,
    read_runtime_config,
    update_runtime_config,
)

from services.llm_service import LocalLLMService, llm_service
from services.provider_adapters import (
    SUPPORTED_PROVIDERS,
    build_provider_adapter,
    normalize_provider_name,
)


# -----------------------------------------------------
# PROVIDERS
# -----------------------------------------------------

_ALLOWED_PROVIDERS = set(SUPPORTED_PROVIDERS)


def _enabled_providers(raw_config: dict[str, Any]) -> list[str]:
    """Read the per-profile enablement state from the existing runtime config."""
    raw = str(raw_config.get("HEL_LLM_ENABLED_PROVIDERS") or "").strip()
    if not raw:
        active = normalize_provider_name(raw_config.get("HEL_LLM_PROVIDER") or LLM_PROVIDER)
        return [active] if active in _ALLOWED_PROVIDERS and active != "stub" else ["ollama"]
    values = []
    for item in raw.split(","):
        provider = normalize_provider_name(item)
        if provider in _ALLOWED_PROVIDERS and provider != "stub" and provider not in values:
            values.append(provider)
    return values


def _normalize_provider(provider: str | None) -> str:

    value = normalize_provider_name(provider or LLM_PROVIDER)

    if not value:
        value = "stub"

    if value not in _ALLOWED_PROVIDERS:

        raise ValueError("Unsupported provider")

    return value


# -----------------------------------------------------
# QUICK STATUS
# -----------------------------------------------------

def _quick_connection_status(provider: str, config: dict[str, Any]) -> dict[str, Any]:
    adapter = build_provider_adapter(provider, _adapter_config(config))
    status = adapter.configuration_status()
    if provider == "stub":
        message = "Используется встроенный stub-провайдер."
    elif status["configured"]:
        message = f"{provider} настроен. Модель: {status.get('model') or 'по умолчанию'}."
    else:
        missing = ", ".join(status.get("missing", [])) or "конфигурация"
        message = f"{provider} не настроен: {missing}."
    return {
        "ok": bool(status["configured"]),
        "provider": provider,
        "model": status.get("model"),
        "message": message,
        "implemented": bool(status.get("implemented")),
        "missing": status.get("missing", []),
    }


def _ensure_provider_activatable(provider: str, config: dict[str, Any]) -> None:
    """Reject activation of a provider that cannot serve a chat request.

    ``implemented`` alone is not proof of usability: the provider must also have
    its required configuration.  Availability is deliberately not probed here so
    a temporarily stopped server can still be selected.
    """

    adapter = build_provider_adapter(provider, _adapter_config(config))
    status = adapter.configuration_status()
    if not status.get("implemented"):
        raise ValueError(
            f"Провайдер {provider} не реализован в этой сборке и не может быть активным."
        )
    if not status.get("configured"):
        missing = ", ".join(status.get("missing") or []) or "обязательные параметры"
        raise ValueError(f"Провайдер {provider} не настроен: {missing}.")


def _adapter_config(config: dict[str, Any]) -> dict[str, Any]:
    """Merge persisted runtime values with safe provider defaults."""

    return {
        **config,
        "HEL_OLLAMA_BASE_URL": config.get("HEL_OLLAMA_BASE_URL") or OLLAMA_BASE_URL,
        "HEL_OLLAMA_MODEL": config.get("HEL_OLLAMA_MODEL") or OLLAMA_MODEL,
        "HEL_OLLAMA_THINK": config.get("HEL_OLLAMA_THINK") or "false",
        "HEL_OPENAI_BASE_URL": config.get("HEL_OPENAI_BASE_URL") or OPENAI_BASE_URL,
        "HEL_OPENAI_MODEL": config.get("HEL_OPENAI_MODEL") or OPENAI_MODEL,
        "HEL_OPENAI_API_KEY": config.get("HEL_OPENAI_API_KEY") or OPENAI_API_KEY,
        "HEL_DEEPSEEK_BASE_URL": config.get("HEL_DEEPSEEK_BASE_URL") or "https://api.deepseek.com",
        "HEL_DEEPSEEK_MODEL": config.get("HEL_DEEPSEEK_MODEL") or "deepseek-flash",
        "HEL_DEEPSEEK_API_KEY": config.get("HEL_DEEPSEEK_API_KEY") or "",
        "HEL_FREELLMAPI_BASE_URL": config.get("HEL_FREELLMAPI_BASE_URL") or "",
        "HEL_FREELLMAPI_MODEL": config.get("HEL_FREELLMAPI_MODEL") or "",
        "HEL_FREELLMAPI_API_KEY": config.get("HEL_FREELLMAPI_API_KEY") or "",
    }


def _mask_secret(value: str) -> str:
    value = str(value or "")
    if len(value) > 8:
        return value[:4] + "..." + value[-4:]
    return "***" if value else ""


def _secret_value(payload: dict[str, Any], payload_key: str, env_key: str) -> str:
    """Prefer an explicitly supplied key, otherwise reuse the saved one.

    Settings dialogs submit an empty string when the user does not retype a
    stored key.  An empty value must not shadow the key from the runtime
    config, otherwise "check connection" reports a false configuration error.
    """

    supplied = str(payload.get(payload_key) or "").strip()
    if supplied:
        return supplied
    return str(read_runtime_config(mask_secrets=False).get(env_key, "") or "").strip()


# -----------------------------------------------------
# SETTINGS
# -----------------------------------------------------

def _build_settings_from_runtime() -> dict[str, Any]:

    data = read_runtime_config(mask_secrets=False)

    provider = _normalize_provider(data.get("HEL_LLM_PROVIDER", LLM_PROVIDER))

    base_url = data.get("HEL_OPENAI_BASE_URL", OPENAI_BASE_URL)

    model = data.get("HEL_OPENAI_MODEL", OPENAI_MODEL)

    ollama_base_url = data.get("HEL_OLLAMA_BASE_URL", OLLAMA_BASE_URL)

    ollama_model = data.get("HEL_OLLAMA_MODEL", OLLAMA_MODEL)

    api_key = data.get("HEL_OPENAI_API_KEY", OPENAI_API_KEY)

    return {

        "provider": provider,

        "openai_base_url": base_url,

        "openai_model": model,

        "openai_api_key_masked": _mask_secret(api_key),

        "deepseek_base_url": data.get("HEL_DEEPSEEK_BASE_URL", "https://api.deepseek.com"),

        "deepseek_model": data.get("HEL_DEEPSEEK_MODEL", "deepseek-flash"),

        "deepseek_api_key_masked": _mask_secret(data.get("HEL_DEEPSEEK_API_KEY", "")),

        "ollama_base_url": ollama_base_url,

        "ollama_model": ollama_model,

        "codex_base_url": data.get("HEL_CODEX_BASE_URL", ""),

        "codex_model": data.get("HEL_CODEX_MODEL", ""),

        "codex_api_key_masked": _mask_secret(data.get("HEL_CODEX_API_KEY", "")),

        "claude_base_url": data.get("HEL_ANTHROPIC_BASE_URL", "https://api.anthropic.com/v1"),

        "claude_model": data.get("HEL_ANTHROPIC_MODEL", ""),

        "claude_api_key_masked": _mask_secret(data.get("HEL_ANTHROPIC_API_KEY", "")),

        "freellmapi_base_url": data.get("HEL_FREELLMAPI_BASE_URL", ""),

        "freellmapi_model": str(data.get("HEL_FREELLMAPI_MODEL", "") or "").strip() or "AUTO",

        "freellmapi_api_key_masked": _mask_secret(data.get("HEL_FREELLMAPI_API_KEY", "")),

        "supported_providers": list(SUPPORTED_PROVIDERS),

        "runtime_env_path": str(CONFIG_HOME / ".env"),

        "api_port": API_PORT,

        "restart_required": False,
    }


def get_llm_settings() -> dict[str, Any]:

    return _build_settings_from_runtime()


# -----------------------------------------------------
# SETTINGS BUNDLE
# -----------------------------------------------------

def get_settings_bundle() -> dict[str, Any]:

    raw_config = read_runtime_config(mask_secrets=False)

    provider = _normalize_provider(raw_config.get("HEL_LLM_PROVIDER", LLM_PROVIDER))

    provider_status = _quick_connection_status(provider, raw_config)
    needs_onboarding = not provider_status["ok"]

    profiles = []
    profile_specs = (
        ("ollama", "Ollama", "ollama_base_url", "ollama_model", ""),
        ("openai", "OpenAI", "openai_base_url", "openai_model", "openai_api_key_masked"),
        ("openai_compatible", "OpenAI-compatible", "openai_base_url", "openai_model", "openai_api_key_masked"),
        ("deepseek", "DeepSeek", "deepseek_base_url", "deepseek_model", "deepseek_api_key_masked"),
        ("codex", "Codex", "codex_base_url", "codex_model", "codex_api_key_masked"),
        ("claude", "Claude", "claude_base_url", "claude_model", "claude_api_key_masked"),
        ("freellmapi", "FreeLLMAPI", "freellmapi_base_url", "freellmapi_model", "freellmapi_api_key_masked"),
    )
    settings = _build_settings_from_runtime()
    enabled_providers = _enabled_providers(raw_config)
    for provider_id, label, base_key, model_key, secret_key in profile_specs:
        status_provider = "openai" if provider_id == "openai_compatible" else provider_id
        profile_status = _quick_connection_status(status_provider, raw_config)
        profiles.append({
            "id": provider_id,
            "label": label,
            "base_url": settings.get(base_key, ""),
            "model": settings.get(model_key, ""),
            "api_key_masked": settings.get(secret_key, "") if secret_key else "",
            "active": provider_id == provider,
            "enabled": provider_id in enabled_providers,
            "status": profile_status,
        })

    return {

        "provider": provider,

        "runtime_env_path": str(CONFIG_HOME / ".env"),

        "config": read_runtime_config(mask_secrets=True),

        "llm_connection": provider_status,

        "provider_status": provider_status,

        "supported_providers": list(SUPPORTED_PROVIDERS),

        # Safe, non-secret connection profiles for the desktop settings UI.
        # API keys are masked and never returned in plaintext.
        "profiles": profiles,
        "enabled_providers": enabled_providers,

        "needs_onboarding": needs_onboarding,

        "onboarding_message":
            "Выберите LLM провайдера и сохраните API ключ. "
            "Конфигурация будет автоматически сохранена.",
    }


# -----------------------------------------------------
# SAVE SETTINGS
# -----------------------------------------------------

def save_llm_settings(payload: dict[str, Any]) -> dict[str, Any]:

    current_config = read_runtime_config(mask_secrets=False)
    provider = _normalize_provider(payload.get("provider", current_config.get("HEL_LLM_PROVIDER", LLM_PROVIDER)))

    def persisted_value(payload_key: str, env_key: str, default: str = "") -> str:
        """Keep a saved non-empty value when a dialog submits an empty field.

        The UI submits every profile field of the AI settings page.  An empty
        default (notably FreeLLMAPI base_url) must not erase a configured URL.
        """
        supplied = str(payload.get(payload_key) or "").strip()
        if supplied:
            return supplied
        saved = str(current_config.get(env_key, "") or "").strip()
        if saved:
            return saved
        return str(default or "").strip()

    enabled_payload = payload.get("enabled_providers")
    enabled_providers = None
    if isinstance(enabled_payload, (list, tuple)):
        enabled_providers = []
        for item in enabled_payload:
            normalized = normalize_provider_name(str(item))
            if normalized in _ALLOWED_PROVIDERS and normalized != "stub" and normalized not in enabled_providers:
                enabled_providers.append(normalized)
        if not enabled_providers:
            raise ValueError("At least one provider must remain enabled")
        if provider not in enabled_providers:
            raise ValueError(
                "Активный провайдер должен входить в список включённых провайдеров."
            )
        # Saving one profile must not silently disable unrelated providers.
        for current_provider in _enabled_providers(current_config):
            if current_provider not in enabled_providers:
                enabled_providers.append(current_provider)

    # Lite: local model, FreeLLMAPI and cloud providers with the user's own key
    # (edition_service.LITE_PROVIDERS); only experimental providers are PRO.
    from services.edition_service import provider_allowed

    if not provider_allowed(provider) or any(
        not provider_allowed(item) for item in (enabled_providers or []) if item != "ollama"
        and item not in _enabled_providers(current_config)
    ):
        raise ValueError("Этот провайдер доступен в Jarvis PRO.")

    updates = {

        "HEL_LLM_PROVIDER": provider,

        "HEL_OPENAI_BASE_URL":
            persisted_value("openai_base_url", "HEL_OPENAI_BASE_URL", OPENAI_BASE_URL) or OPENAI_BASE_URL,

        "HEL_OPENAI_MODEL":
            persisted_value("openai_model", "HEL_OPENAI_MODEL", OPENAI_MODEL) or OPENAI_MODEL,

        "HEL_DEEPSEEK_BASE_URL":
            persisted_value("deepseek_base_url", "HEL_DEEPSEEK_BASE_URL", "https://api.deepseek.com") or "https://api.deepseek.com",

        "HEL_DEEPSEEK_MODEL":
            persisted_value("deepseek_model", "HEL_DEEPSEEK_MODEL", "deepseek-flash") or "deepseek-flash",

        "HEL_OLLAMA_BASE_URL":
            persisted_value("ollama_base_url", "HEL_OLLAMA_BASE_URL", OLLAMA_BASE_URL) or OLLAMA_BASE_URL,

        "HEL_OLLAMA_MODEL":
            persisted_value("ollama_model", "HEL_OLLAMA_MODEL", OLLAMA_MODEL) or OLLAMA_MODEL,

        "HEL_OLLAMA_THINK":
            persisted_value("ollama_think", "HEL_OLLAMA_THINK", "false").lower() or "false",

        "HEL_CODEX_BASE_URL":
            persisted_value("codex_base_url", "HEL_CODEX_BASE_URL"),

        "HEL_CODEX_MODEL":
            persisted_value("codex_model", "HEL_CODEX_MODEL"),

        "HEL_ANTHROPIC_BASE_URL":
            persisted_value("claude_base_url", "HEL_ANTHROPIC_BASE_URL", "https://api.anthropic.com/v1")
            or "https://api.anthropic.com/v1",

        "HEL_ANTHROPIC_MODEL":
            persisted_value("claude_model", "HEL_ANTHROPIC_MODEL"),

        "HEL_FREELLMAPI_BASE_URL":
            persisted_value("freellmapi_base_url", "HEL_FREELLMAPI_BASE_URL"),

        "HEL_FREELLMAPI_MODEL":
            persisted_value("freellmapi_model", "HEL_FREELLMAPI_MODEL", "AUTO") or "AUTO",

        "HEL_LLM_REQUEST_TIMEOUT":
            str(int(payload.get("llm_request_timeout", LLM_REQUEST_TIMEOUT) or LLM_REQUEST_TIMEOUT)),

        "HEL_LLM_MAX_RETRIES":
            str(int(payload.get("llm_max_retries", LLM_MAX_RETRIES) or LLM_MAX_RETRIES)),

        "HEL_NETWORK_REQUEST_TIMEOUT":
            str(int(payload.get("network_request_timeout", NETWORK_REQUEST_TIMEOUT) or NETWORK_REQUEST_TIMEOUT)),

        "HEL_NETWORK_MAX_RETRIES":
            str(int(payload.get("network_max_retries", NETWORK_MAX_RETRIES) or NETWORK_MAX_RETRIES)),
    }
    if enabled_providers is not None:
        updates["HEL_LLM_ENABLED_PROVIDERS"] = ",".join(enabled_providers)

    api_key = payload.get("openai_api_key")

    if api_key is not None:

        cleaned = str(api_key).strip()

        if cleaned:

            updates["HEL_OPENAI_API_KEY"] = cleaned

    for payload_key, env_key in (
        ("codex_api_key", "HEL_CODEX_API_KEY"),
        ("claude_api_key", "HEL_ANTHROPIC_API_KEY"),
        ("freellmapi_api_key", "HEL_FREELLMAPI_API_KEY"),
        ("deepseek_api_key", "HEL_DEEPSEEK_API_KEY"),
    ):
        secret = payload.get(payload_key)
        if secret is not None and str(secret).strip():
            updates[env_key] = str(secret).strip()

    # Validate against the configuration that would be persisted.  Nothing is
    # written when the provider cannot actually serve a request.
    candidate_config = {**current_config, **updates}
    _ensure_provider_activatable(provider, candidate_config)

    update_runtime_config(updates)

    llm_service.reload_config()

    return get_settings_bundle()


# -----------------------------------------------------
# TEST SETTINGS
# -----------------------------------------------------

async def test_llm_settings(payload: dict[str, Any]) -> dict[str, Any]:

    provider = _normalize_provider(payload.get("provider", LLM_PROVIDER))

    service = LocalLLMService()

    overrides = {

        "HEL_LLM_PROVIDER": provider,

        "HEL_OPENAI_BASE_URL":
            str(payload.get("openai_base_url", OPENAI_BASE_URL)).strip() or OPENAI_BASE_URL,

        "HEL_OPENAI_MODEL":
            str(payload.get("openai_model", OPENAI_MODEL)).strip() or OPENAI_MODEL,

        "HEL_DEEPSEEK_BASE_URL":
            str(payload.get("deepseek_base_url", "https://api.deepseek.com")).strip() or "https://api.deepseek.com",

        "HEL_DEEPSEEK_MODEL":
            str(payload.get("deepseek_model", "deepseek-flash")).strip() or "deepseek-flash",

        "HEL_DEEPSEEK_API_KEY":
            _secret_value(payload, "deepseek_api_key", "HEL_DEEPSEEK_API_KEY"),

        "HEL_OLLAMA_BASE_URL":
            str(payload.get("ollama_base_url", OLLAMA_BASE_URL)).strip() or OLLAMA_BASE_URL,

        "HEL_OLLAMA_MODEL":
            str(payload.get("ollama_model", OLLAMA_MODEL)).strip() or OLLAMA_MODEL,

        "HEL_OLLAMA_THINK":
            str(payload.get("ollama_think", "false")).strip().lower() or "false",

        "HEL_CODEX_API_KEY":
            _secret_value(payload, "codex_api_key", "HEL_CODEX_API_KEY"),

        "HEL_CODEX_MODEL":
            str(payload.get("codex_model", "")).strip(),

        "HEL_ANTHROPIC_API_KEY":
            _secret_value(payload, "claude_api_key", "HEL_ANTHROPIC_API_KEY"),

        "HEL_ANTHROPIC_MODEL":
            str(payload.get("claude_model", "")).strip(),

        "HEL_FREELLMAPI_API_KEY":
            _secret_value(payload, "freellmapi_api_key", "HEL_FREELLMAPI_API_KEY"),

        "HEL_FREELLMAPI_BASE_URL":
            str(payload.get("freellmapi_base_url", "")).strip()
            or str(read_runtime_config(mask_secrets=False).get("HEL_FREELLMAPI_BASE_URL", "")).strip(),

        "HEL_FREELLMAPI_MODEL":
            str(payload.get("freellmapi_model", "AUTO")).strip() or "AUTO",

        "HEL_OPENAI_API_KEY":
            _secret_value(payload, "openai_api_key", "HEL_OPENAI_API_KEY") or OPENAI_API_KEY,

        "HEL_LLM_REQUEST_TIMEOUT":
            str(int(payload.get("llm_request_timeout", LLM_REQUEST_TIMEOUT) or LLM_REQUEST_TIMEOUT)),

        "HEL_LLM_MAX_RETRIES":
            str(int(payload.get("llm_max_retries", LLM_MAX_RETRIES) or LLM_MAX_RETRIES)),
    }

    return await service.test_connection_with_overrides(overrides)
