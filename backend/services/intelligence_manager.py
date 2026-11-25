"""IntelligenceManager: one Jarvis, many models (Voice 2.0 stage 3).

Chooses the provider for every request and switches without the user
noticing.  History and memory belong to Jarvis (ChatStore + conversation
context); a provider only receives the same messages in its own format
(provider_adapters).

Modes (``HEL_INTELLIGENCE_MODE``):
  auto    - free cloud providers that are configured and healthy, then the
            local model; a short voice question goes to the local model first
            (first token ~0.3 s locally vs ~1.5 s in the cloud).
  online  - cloud providers only.
  local   - the local model only (Ollama).
  <name>  - one provider (e.g. ``nvidia``), the local model as a safety net.
  legacy  - the old single ``HEL_LLM_PROVIDER`` behaviour.

Resilience: per-provider health with a circuit breaker (401 -> 1 h, 403/451
region block -> 24 h, 404 model missing -> 6 h, 429 -> 1 min, other errors
3x -> 1 min doubling up to 15 min); a first-token budget for voice so a slow
cloud never makes Jarvis silent; a reply cut in the middle is continued by
the next provider without repeating what was already produced.
"""

from __future__ import annotations

import logging
import queue
import re
import threading
import time
from dataclasses import dataclass, field

from services.provider_adapters import (
    ProviderConfigurationError,
    ProviderRequestError,
    build_provider_adapter,
)

logger = logging.getLogger("jarvis.intelligence")

LOCAL = "ollama"
CLOUD_ORDER = ("nvidia", "freellmapi", "openai_compatible", "openai", "deepseek")
FREE_CLOUD = {"nvidia", "freellmapi"}
COMPLEX_MARKERS = re.compile(
    r"почему|зачем|объясни|расскажи|как работает|как устроен|сравни|чем отлича|план|подробн|"
    r"проанализ|напиши|придумай|посоветуй|помоги|что лучше|разбер|докажи|пошагово|историю|сказку",
    re.IGNORECASE,
)


@dataclass
class ProviderHealth:
    failures: int = 0
    open_until: float = 0.0
    last_error: str = ""
    region_blocked: bool = False
    ttft_ewma: float | None = None
    last_ok: float = 0.0
    calls: int = 0

    def available(self, now: float) -> bool:
        return now >= self.open_until

    def as_dict(self, now: float) -> dict:
        return {
            "available": self.available(now),
            "retry_in_s": max(0, round(self.open_until - now)),
            "failures": self.failures,
            "last_error": self.last_error,
            "region_blocked": self.region_blocked,
            "first_token_s": round(self.ttft_ewma, 2) if self.ttft_ewma is not None else None,
            "calls": self.calls,
        }


class FirstTokenTimeout(RuntimeError):
    pass


@dataclass
class _Run:
    provider: str
    produced: list[str] = field(default_factory=list)


class IntelligenceManager:
    def __init__(self, clock=time.monotonic) -> None:
        self._clock = clock
        # Adapter factory; LocalLLMService passes its own module-level
        # build_provider_adapter so existing test patches keep working.
        self.factory = build_provider_adapter
        self._lock = threading.Lock()
        self._health: dict[str, ProviderHealth] = {}
        self.last_provider = ""
        self.last_model = ""
        self.last_switch_reason = ""

    # -- health ---------------------------------------------------------------
    def health(self, provider: str) -> ProviderHealth:
        with self._lock:
            return self._health.setdefault(provider, ProviderHealth())

    def record_success(self, provider: str, ttft: float | None) -> None:
        health = self.health(provider)
        with self._lock:
            health.failures = 0
            health.open_until = 0.0
            health.last_error = ""
            health.region_blocked = False
            health.last_ok = self._clock()
            health.calls += 1
            if ttft is not None:
                health.ttft_ewma = ttft if health.ttft_ewma is None else 0.7 * health.ttft_ewma + 0.3 * ttft

    def record_failure(self, provider: str, error: BaseException) -> None:
        health = self.health(provider)
        status = getattr(error, "status_code", None)
        now = self._clock()
        with self._lock:
            health.calls += 1
            health.failures += 1
            health.last_error = type(error).__name__ + (f" {status}" if status else "")
            if isinstance(error, ProviderConfigurationError):
                pause = 3600.0
            elif status in (403, 451):
                health.region_blocked = True
                pause = 24 * 3600.0
            elif status == 401:
                pause = 3600.0
            elif status == 404:
                pause = 6 * 3600.0
            elif status == 429:
                pause = 60.0
            elif isinstance(error, FirstTokenTimeout):
                # Slow, not broken: skip it for the next voice turns only.
                pause = 30.0
            elif health.failures >= 3:
                pause = min(900.0, 60.0 * (2 ** (health.failures - 3)))
            else:
                pause = 0.0
            health.open_until = max(health.open_until, now + pause)
        logger.warning("intelligence.provider_failed provider=%s error=%s pause_s=%s",
                       provider, health.last_error, round(pause))

    # -- selection ------------------------------------------------------------
    @staticmethod
    def mode(getenv) -> str:
        return str(getenv("HEL_INTELLIGENCE_MODE", "auto") or "auto").strip().lower()

    def _configured(self, provider: str, config: dict, factory=None) -> bool:
        try:
            return bool((factory or self.factory)(provider, config).configuration_status().get("configured"))
        except Exception:  # noqa: BLE001
            return False

    @staticmethod
    def _allowed(provider: str) -> bool:
        try:
            from services.edition_service import provider_allowed

            return provider_allowed(provider)
        except Exception:  # noqa: BLE001
            return True

    @staticmethod
    def is_simple(text: str) -> bool:
        text = str(text or "").strip()
        return len(text) <= 60 and not COMPLEX_MARKERS.search(text)

    def candidates(self, getenv, config: dict, *, purpose: str = "text", text: str = "", factory=None) -> list[str]:
        mode = self.mode(getenv)
        if mode == "legacy":
            return [str(getenv("HEL_LLM_PROVIDER", LOCAL) or LOCAL).strip().lower()]
        enabled = {
            item.strip().lower() for item in str(getenv("HEL_LLM_ENABLED_PROVIDERS", "") or "").split(",")
            if item.strip()
        }
        allow_paid = str(getenv("HEL_INTELLIGENCE_ALLOW_PAID", "") or "").strip().lower() in {"1", "on", "true", "yes"}
        cloud = [
            provider for provider in CLOUD_ORDER
            if (provider == "nvidia" or provider in enabled)
            and (provider in FREE_CLOUD or allow_paid or provider in enabled)
            and self._allowed(provider)
            and self._configured(provider, config, factory)
        ]
        now = self._clock()
        cloud = [provider for provider in cloud if self.health(provider).available(now)]
        if mode == "local":
            return [LOCAL]
        if mode == "online":
            return cloud
        if mode != "auto":  # one chosen provider, local model as the safety net
            return [mode] + ([LOCAL] if mode != LOCAL else [])
        local_first = (
            purpose == "voice"
            and self.is_simple(text)
            and str(getenv("HEL_INTELLIGENCE_LOCAL_FIRST_SIMPLE", "on") or "on").lower() not in {"0", "off", "false"}
        )
        return [LOCAL] + cloud if local_first else cloud + [LOCAL]

    # -- execution ------------------------------------------------------------
    @staticmethod
    def _budget(getenv, purpose: str, provider: str) -> float | None:
        if provider == LOCAL:
            return None  # the last resort: never give up on it for latency
        key = "HEL_FIRST_TOKEN_BUDGET_MS" if purpose == "voice" else "HEL_FIRST_TOKEN_BUDGET_TEXT_MS"
        default = "1500" if purpose == "voice" else "12000"
        try:
            return max(0.2, float(getenv(key, default) or default) / 1000.0)
        except (TypeError, ValueError):
            return float(default) / 1000.0

    @staticmethod
    def _continuation(messages: list[dict], produced: str) -> list[dict]:
        """The next provider continues a reply cut in the middle, no repeats."""
        return list(messages) + [
            {"role": "assistant", "content": produced},
            {"role": "user", "content": "Продолжи свой ответ ровно с того места, где он оборвался. "
                                        "Не повторяй уже сказанное и не здоровайся заново."},
        ]

    def stream(self, messages: list[dict], system_prompt: str | None, config: dict, getenv, *,
               purpose: str = "text", stop: threading.Event | None = None, factory=None):
        """Yield deltas from the best available provider, switching on failure."""
        user_text = next((m.get("content", "") for m in reversed(messages) if m.get("role") == "user"), "")
        factory = factory or self.factory
        order = self.candidates(getenv, config, purpose=purpose, text=user_text, factory=factory)
        if not order:
            order = [LOCAL]
        produced = ""
        last_error: BaseException | None = None
        for index, provider in enumerate(order):
            if stop is not None and stop.is_set():
                return
            request = self._continuation(messages, produced) if produced else messages
            budget = self._budget(getenv, purpose, provider) if not produced and index < len(order) - 1 else None
            began = self._clock()
            first_at = None
            try:
                adapter = factory(provider, config)
                for delta in self._pull(adapter, request, system_prompt, budget, stop):
                    if first_at is None:
                        first_at = self._clock() - began
                        if provider != self.last_provider:
                            self.last_switch_reason = f"{self.last_provider or '-'} -> {provider}"
                        self.last_provider = provider
                        self.last_model = getattr(adapter, "model", "") or ""
                    produced += delta
                    yield delta
                self.record_success(provider, first_at)
                return
            except GeneratorExit:
                raise
            except BaseException as error:  # noqa: BLE001 - try the next provider
                if stop is not None and stop.is_set():
                    return
                last_error = error
                self.record_failure(provider, error)
                logger.info("intelligence.switch from=%s produced_chars=%s", provider, len(produced))
        if last_error is not None:
            raise last_error

    def _pull(self, adapter, messages, system_prompt, budget: float | None, stop: threading.Event | None):
        """Iterate a provider stream; enforce the first-token budget."""
        if budget is None:
            stream = adapter.stream_chat(messages, system_prompt)
            try:
                for delta in stream:
                    if stop is not None and stop.is_set():
                        return
                    yield str(delta)
            finally:
                close = getattr(stream, "close", None)
                if callable(close):
                    close()
            return
        items: queue.Queue = queue.Queue()
        abandon = threading.Event()

        def produce():
            stream = adapter.stream_chat(messages, system_prompt)
            try:
                for delta in stream:
                    if abandon.is_set():
                        break
                    items.put(("delta", str(delta)))
                items.put(("done", None))
            except BaseException as error:  # noqa: BLE001
                items.put(("error", error))
            finally:
                close = getattr(stream, "close", None)
                if callable(close):
                    try:
                        close()
                    except Exception:  # noqa: BLE001
                        pass

        threading.Thread(target=produce, name="jarvis-llm-stream", daemon=True).start()
        first = True
        try:
            while True:
                try:
                    kind, value = items.get(timeout=budget if first else None)
                except queue.Empty:
                    raise FirstTokenTimeout(f"no first token in {budget:.1f} s") from None
                if kind == "done":
                    return
                if kind == "error":
                    raise value
                if stop is not None and stop.is_set():
                    return
                first = False
                yield value
        finally:
            abandon.set()

    def chat(self, messages: list[dict], system_prompt: str | None, config: dict, getenv, *,
             purpose: str = "text", factory=None):
        """Non-streaming request with the same provider order and fallback."""
        user_text = next((m.get("content", "") for m in reversed(messages) if m.get("role") == "user"), "")
        factory = factory or self.factory
        order = self.candidates(getenv, config, purpose=purpose, text=user_text, factory=factory) or [LOCAL]
        last_error: BaseException | None = None
        for provider in order:
            began = self._clock()
            try:
                response = factory(provider, config).chat(messages, system_prompt)
                if not str(response.text or "").strip():
                    raise ProviderRequestError(provider, "empty_response")
                self.record_success(provider, self._clock() - began)
                self.last_provider, self.last_model = provider, response.model or ""
                return response
            except BaseException as error:  # noqa: BLE001
                last_error = error
                self.record_failure(provider, error)
        raise last_error if last_error else ProviderRequestError(LOCAL, "no_provider")

    def status(self, getenv=None, config: dict | None = None) -> dict:
        now = self._clock()
        with self._lock:
            health = {name: item.as_dict(now) for name, item in self._health.items()}
        result = {
            "last_provider": self.last_provider,
            "last_model": self.last_model,
            "last_switch": self.last_switch_reason,
            "providers": health,
        }
        if getenv is not None:
            result["mode"] = self.mode(getenv)
            result["order_text"] = self.candidates(getenv, config or {}, purpose="text")
            result["order_voice_simple"] = self.candidates(getenv, config or {}, purpose="voice", text="привет")
        return result


INTELLIGENCE = IntelligenceManager()
