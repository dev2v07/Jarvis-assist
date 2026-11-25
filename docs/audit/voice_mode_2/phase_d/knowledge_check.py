"""Knowledge Library in Voice Mode on the real data\\Bible (Phase D).

Read-only: the catalogs are only searched; nothing is written to data\\Bible,
no model, no TTS, no database.  The service is built exactly like main.py
builds it (including the Lite/PRO edition gate) and then driven through the
voice runtime's own entry point `_respond_conversationally`, with the model
and the speaker replaced by recorders so the result shows which source
actually answered.

Usage: python knowledge_check.py <repo-root> <output.json>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]).resolve()
sys.path.insert(0, str(ROOT / "backend"))

QUERIES = [
    # Encyclopedia cards (real headings in library/Encyclopedia)
    ("encyclopedia", "что известно о марсе"),
    ("encyclopedia", "почему у луны есть фазы"),
    ("encyclopedia", "что такое световой год"),
    ("encyclopedia", "как улучшить сон"),
    ("encyclopedia", "что делать если болит голова"),
    # Entertainment
    ("entertainment", "расскажи анекдот"),
    ("entertainment", "расскажи рецепт блинов"),
    ("guided", "у меня есть курица что приготовить"),
    # Conversational library
    ("conversational", "как дела"),
    ("conversational", "привет джарвис"),
    # Indexed courses
    ("indexed", "что такое компрессор при сведении"),
    ("indexed", "какой процессор intel core i7 920"),
    # Must not be answered from the library
    ("none", "сколько будет семнадцать умножить на три"),
    ("none", "придумай название для моего кота"),
]


def main() -> int:
    from services.edition_service import feature_allowed, gate_knowledge_service
    from services.knowledge_search_service import KnowledgeSearchService
    from services.local_response_service import LocalResponseService
    from services.voice_runtime import VoiceRuntime

    backend = ROOT / "backend"
    service = KnowledgeSearchService(backend, LocalResponseService(backend))
    gate_knowledge_service(service)
    report = {"edition_knowledge_library": bool(feature_allowed("knowledge_library")), "rows": []}

    runtime = VoiceRuntime(backend, knowledge_search_service=service)
    runtime._enabled = False
    runtime._start_model_acknowledgement = lambda: None
    spoken: list[str] = []
    runtime._deliver_answer = lambda text, **kw: (spoken.append(("tts", text)), True)[1]
    runtime._deliver_library_wav = lambda knowledge, response, **kw: False
    model_prompts: list[list] = []

    class FakeLLM:
        def __init__(self, *a, **k):
            pass

        async def chat_stream(self, messages):
            model_prompts.append(messages)
            yield "Ответ модели."

    for expected, query in QUERIES:
        spoken.clear()
        model_prompts.clear()
        runtime._conversation_history = []
        guided = None
        try:
            from services.guided_session_service import GUIDED_SESSIONS

            guided = GUIDED_SESSIONS.ingredient_query(query)
        except Exception:
            guided = None
        bundle = service.context_bundle(query, 6)
        answer = service.answer(query, [])
        with mock.patch("services.llm_service.LocalLLMService", FakeLLM):
            runtime._respond_conversationally(query)
        used_model = bool(model_prompts)
        library_context = ""
        if used_model:
            system = str(model_prompts[0][0].get("content") or "")
            library_context = "Knowledge 3.0" if "Knowledge 3.0" in system else ""
        report["rows"].append({
            "expected": expected,
            "query": query,
            "answer_source": (answer or {}).get("source"),
            "answer_title": (answer or {}).get("title"),
            "answer_chars": len(str((answer or {}).get("answer") or "")),
            "context_modules": bundle.get("modules"),
            "multi_source": bundle.get("multi_source"),
            "ingredient_query": bool(guided),
            "voice_route": "model" if used_model else ("library" if spoken else "none"),
            "library_context_in_prompt": bool(library_context),
            "spoken_chars": len(spoken[0][1]) if spoken else 0,
        })

    # Retrieval error must not be reported as a model failure.
    runtime._last_error = ""
    with mock.patch.object(service, "answer", side_effect=RuntimeError("catalog unreadable")), \
            mock.patch.object(service, "context_bundle", side_effect=RuntimeError("catalog unreadable")), \
            mock.patch("services.llm_service.LocalLLMService", FakeLLM):
        spoken.clear()
        model_prompts.clear()
        runtime._respond_conversationally("что известно о марсе")
    report["retrieval_error"] = {
        "last_error": runtime._last_error,
        "model_used_as_fallback": bool(model_prompts),
        "spoken": bool(spoken),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("knowledge_library feature:", report["edition_knowledge_library"])
    for row in report["rows"]:
        print(f"{row['expected']:14s} {row['query'][:40]:40s} src={str(row['answer_source'])[:16]:16s} "
              f"route={row['voice_route']:7s} ctx={row['context_modules']} prompt_ctx={row['library_context_in_prompt']}")
    print("retrieval error:", report["retrieval_error"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
