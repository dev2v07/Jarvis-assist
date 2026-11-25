"""Voice generation path against the configured providers (Phase D).

Drives VoiceRuntime._stream_response (the exact streaming + cancellation code
used by Voice Mode) through LocalLLMService for each provider.  The prompt is
synthetic and contains no user data.  Keys are read from the existing runtime
config by LocalLLMService itself and are never printed.

Usage: python provider_check.py <repo-root> <output.json> <provider> [...]
"""

from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]).resolve()
PROVIDERS = sys.argv[3:] or ["ollama"]
sys.path.insert(0, str(ROOT / "backend"))

PROMPT = [
    {"role": "system", "content": "Отвечай по-русски одним коротким предложением."},
    {"role": "user", "content": "Скажи, что голосовая проверка связи прошла успешно."},
]


def main() -> int:
    from services.llm_service import LocalLLMService
    from services.voice_runtime import TurnCancelled, VoiceRuntime

    runtime = VoiceRuntime.__new__(VoiceRuntime)
    results = []
    for provider in PROVIDERS:
        entry = {"provider": provider}
        llm = LocalLLMService(overrides={
            "HEL_LLM_PROVIDER": provider,
            "HEL_OLLAMA_NUM_PREDICT": "48",
            "HEL_LLM_MAX_RETRIES": "0",
        })
        # 1) normal streamed answer
        runtime._generation_cancel = threading.Event()
        runtime._generation_turn_id = ""
        runtime._generation_on_delta = None
        chunks = []
        runtime._generation_on_delta = lambda delta: chunks.append(delta)
        started = time.perf_counter()
        try:
            text = VoiceRuntime._run_generation(runtime._stream_response(llm, PROMPT))
            entry["ok"] = bool(str(text).strip())
            entry["chars"] = len(str(text))
            entry["deltas"] = len(chunks)
            entry["streamed"] = len(chunks) > 1
        except Exception as error:
            entry["ok"] = False
            entry["error"] = f"{type(error).__name__}: {str(error)[:160]}"
        entry["total_ms"] = round((time.perf_counter() - started) * 1000, 1)
        # 2) cancellation while waiting for the provider
        cancel = threading.Event()
        runtime._generation_cancel = cancel
        runtime._generation_on_delta = None
        threading.Timer(0.3, cancel.set).start()
        started = time.perf_counter()
        try:
            VoiceRuntime._run_generation(runtime._stream_response(llm, PROMPT))
            entry["cancel"] = "finished before cancel"
        except TurnCancelled:
            entry["cancel"] = "cancelled"
        except Exception as error:
            entry["cancel"] = f"error {type(error).__name__}"
        entry["cancel_return_ms"] = round((time.perf_counter() - started) * 1000, 1)
        results.append(entry)
        print(json.dumps(entry, ensure_ascii=False))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
