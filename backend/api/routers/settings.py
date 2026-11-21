"""Settings API router."""

from __future__ import annotations

import requests
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from config import read_runtime_config
from services.config_service import get_settings_bundle, save_llm_settings, test_llm_settings

router = APIRouter()


class LLMSettingsRequest(BaseModel):
    provider: str = "ollama"
    enabled_providers: list[str] | None = None
    openai_base_url: str = ""
    openai_model: str = ""
    openai_api_key: str | None = None
    deepseek_base_url: str = ""
    deepseek_model: str = ""
    deepseek_api_key: str | None = None
    ollama_base_url: str = ""
    ollama_model: str = ""
    ollama_think: str = "false"
    codex_base_url: str = ""
    codex_model: str = ""
    codex_api_key: str | None = None
    claude_base_url: str = ""
    claude_model: str = ""
    claude_api_key: str | None = None
    freellmapi_base_url: str = ""
    freellmapi_model: str = ""
    freellmapi_api_key: str | None = None
    llm_request_timeout: int = 45
    llm_max_retries: int = 2


@router.get("/settings/llm")
def llm_settings():
    return get_settings_bundle()


@router.post("/settings/llm/test")
async def llm_settings_test(payload: LLMSettingsRequest):
    try:
        return await test_llm_settings(payload.model_dump(exclude_none=True, exclude_unset=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/settings/llm")
def llm_settings_save(payload: LLMSettingsRequest):
    # Provider dialogs submit one profile at a time.  Pydantic defaults for
    # omitted fields must not be mistaken for intentional empty values, or a
    # FreeLLMAPI save can erase Ollama (and vice versa).
    try:
        return save_llm_settings(payload.model_dump(exclude_none=True, exclude_unset=True))
    except ValueError as exc:
        # A rejected activation must be a clear client error, not a 500.
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/settings/llm/models")
def llm_models(provider: str = "ollama", base_url: str = "", api_key: str = ""):
    """Return models from providers that expose a standard model catalogue."""
    provider = provider.strip().lower().replace("-", "_")
    try:
        # Keep persisted credentials server-side. The UI only receives a mask,
        # so an empty api_key here means "use the already saved profile key".
        if not api_key and provider in {"openai", "openai_compatible", "deepseek", "freellmapi"}:
            runtime = read_runtime_config(mask_secrets=False)
            key_name = {
                "openai": "HEL_OPENAI_API_KEY",
                "openai_compatible": "HEL_OPENAI_API_KEY",
                "deepseek": "HEL_DEEPSEEK_API_KEY",
                "freellmapi": "HEL_FREELLMAPI_API_KEY",
            }[provider]
            api_key = str(runtime.get(key_name) or "").strip()
        if provider == "ollama":
            url = (base_url or "http://127.0.0.1:11434").rstrip("/") + "/api/tags"
            response = requests.get(url, timeout=5)
            response.raise_for_status()
            data = response.json()
            return {"ok": True, "models": [item.get("name") for item in data.get("models", []) if item.get("name")]}
        if provider in {"openai", "openai_compatible", "deepseek", "freellmapi"} and base_url and api_key:
            response = requests.get(
                base_url.rstrip("/") + "/models", headers={"Authorization": f"Bearer {api_key}"}, timeout=8
            )
            response.raise_for_status()
            data = response.json()
            return {"ok": True, "models": [item.get("id") for item in data.get("data", []) if item.get("id")]}
        return {"ok": False, "models": [], "message": "Для этого провайдера каталог моделей не подключён."}
    except (requests.RequestException, ValueError, TypeError):
        return {"ok": False, "models": [], "message": "Не удалось получить список моделей."}
