"""Voice 2.0 stage 0: NVIDIA API (integrate.api.nvidia.com) with real requests.

The key is read from the local file given on the command line and is never
printed, logged or written to results (any accidental occurrence is masked).
Same dialogue scenarios and system prompt as E1, so results are comparable
with the local models.

Usage:
  python nv_bench.py <key-file> <out-dir> list
  python nv_bench.py <key-file> <out-dir> run <model> [<model> ...]
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import requests

sys.argv_backup = list(sys.argv)
KEY = Path(sys.argv[1]).read_text(encoding="utf-8").strip()
OUT = Path(sys.argv[2]).resolve()
MODE = sys.argv[3]
API = "https://integrate.api.nvidia.com/v1"
HEADERS = {"Authorization": f"Bearer {KEY}", "Accept": "application/json"}

# reuse E1 prompt and scenarios without running its CLI
sys.argv = [sys.argv[0], str(OUT)]
sys.path.insert(0, str(Path(__file__).parent))
import e1_llm_bench as e1  # noqa: E402

sys.argv = sys.argv_backup


def mask(text: str) -> str:
    return str(text).replace(KEY, "***")


def list_models() -> None:
    response = requests.get(f"{API}/models", headers=HEADERS, timeout=30)
    info = {"status": response.status_code, "headers": {k: v for k, v in response.headers.items()
                                                         if k.lower().startswith(("x-ratelimit", "retry", "date"))}}
    data = response.json() if response.ok else {"error": mask(response.text[:500])}
    models = sorted(item["id"] for item in data.get("data", []))
    info["count"] = len(models)
    info["models"] = models
    (OUT / "nv_models.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"status": info["status"], "count": len(models)}, ensure_ascii=False))


NO_THINK = {"chat_template_kwargs": {"enable_thinking": False, "thinking": False}}
_no_think_ok: dict[str, bool] = {}


def chat(model: str, messages: list[dict]) -> dict:
    began = time.perf_counter()
    first = think_first = None
    text, usage, finish, error = [], {}, None, None
    body = {"model": model, "messages": messages, "stream": True, "temperature": 0.6, "max_tokens": 700,
            "stream_options": {"include_usage": True}}
    if _no_think_ok.get(model, True):
        body.update(NO_THINK)
    try:
        with requests.post(f"{API}/chat/completions", headers={**HEADERS, "Accept": "text/event-stream"},
                           json=body, stream=True, timeout=(10, 60)) as response:
            if response.status_code in (400, 422) and model not in _no_think_ok:
                _no_think_ok[model] = False  # provider rejects the switch: retry plain
                return chat(model, messages)
            _no_think_ok.setdefault(model, True)
            if not response.ok:
                return {"text": "", "error": f"HTTP {response.status_code}: {mask(response.text[:300])}",
                        "total_s": round(time.perf_counter() - began, 2)}
            for line in response.iter_lines():
                if not line or not line.startswith(b"data: ") or line == b"data: [DONE]":
                    continue
                data = json.loads(line[6:])
                usage = data.get("usage") or usage
                for choice in data.get("choices") or []:
                    delta = choice.get("delta") or {}
                    if think_first is None and (delta.get("reasoning_content") or delta.get("reasoning")):
                        think_first = time.perf_counter() - began
                    piece = delta.get("content") or ""
                    if piece and first is None and piece.strip():
                        first = time.perf_counter() - began
                    text.append(piece)
                    finish = choice.get("finish_reason") or finish
    except requests.RequestException as exc:
        error = mask(f"{type(exc).__name__}: {str(exc)[:200]}")
    total = time.perf_counter() - began
    tokens = usage.get("completion_tokens") or 0
    gen_s = total - (first or 0)
    return {
        "text": "".join(text).strip(), "ttft_s": round(first, 2) if first is not None else None,
        "total_s": round(total, 2), "tokens": tokens,
        "tok_per_s": round(tokens / gen_s, 1) if tokens and gen_s > 0 else None,
        "done_reason": finish, "error": error,
        "reasoning_first_s": round(think_first, 2) if think_first is not None else None,
        "no_think_sent": _no_think_ok.get(model, True),
    }


def run(models: list[str]) -> None:
    for model in models:
        result = {"model": model, "scenarios": []}
        for scenario in e1.SCENARIOS:
            messages = [{"role": "system", "content": e1.SYSTEM}] + list(scenario.get("history", []))
            turns = []
            for user in scenario["turns"]:
                messages.append({"role": "user", "content": user})
                answer = chat(model, messages)
                messages.append({"role": "assistant", "content": answer["text"]})
                turns.append({"user": user, **answer})
            result["scenarios"].append({"id": scenario["id"], "turns": turns})
            print(model, scenario["id"], [(t.get("ttft_s"), t.get("tok_per_s"), t.get("tokens"),
                                           (t.get("error") or "")[:80]) for t in turns], flush=True)
            errors = [t for s in result["scenarios"] for t in s["turns"] if t.get("error")]
            if len(errors) >= 4:  # unstable or unavailable model: stop wasting quota
                break
        stats = [t for s in result["scenarios"] for t in s["turns"] if not t.get("error")]
        ttft = sorted(t["ttft_s"] for t in stats if t["ttft_s"] is not None)
        speed = sorted(t["tok_per_s"] for t in stats if t["tok_per_s"])
        total = sorted(t["total_s"] for t in stats)
        result["summary"] = {
            "ok_turns": len(stats),
            "errors": sum(1 for s in result["scenarios"] for t in s["turns"] if t.get("error")),
            "ttft_median_s": ttft[len(ttft) // 2] if ttft else None,
            "ttft_max_s": ttft[-1] if ttft else None,
            "tok_per_s_median": speed[len(speed) // 2] if speed else None,
            "total_median_s": total[len(total) // 2] if total else None,
        }
        safe = model.replace("/", "_").replace(":", "_")
        (OUT / f"nv_{safe}.json").write_text(mask(json.dumps(result, ensure_ascii=False, indent=2)), encoding="utf-8")
        print("SUMMARY", model, json.dumps(result["summary"], ensure_ascii=False), flush=True)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    if MODE == "list":
        list_models()
    elif MODE == "probe":  # 3 single-turn requests per model, 60 s read timeout
        rows = []
        for model in sys.argv[4:]:
            for scenario in (e1.SCENARIOS[4], e1.SCENARIOS[5], e1.SCENARIOS[2]):
                answer = chat(model, [{"role": "system", "content": e1.SYSTEM},
                                      {"role": "user", "content": scenario["turns"][0]}])
                row = {"model": model, "scenario": scenario["id"], **answer}
                rows.append(row)
                print(json.dumps({k: (v[:80] if isinstance(v, str) else v) for k, v in row.items()},
                                 ensure_ascii=False), flush=True)
        (OUT / "nv_probe.json").write_text(mask(json.dumps(rows, ensure_ascii=False, indent=2)), encoding="utf-8")
    else:
        run(sys.argv[4:])
