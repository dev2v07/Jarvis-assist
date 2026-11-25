"""E1/E2: local LLMs on identical Russian voice-dialogue scenarios.

Talks to the local Ollama HTTP API only (127.0.0.1:11434).  Does not change
Jarvis settings or the default model.  Each model runs every scenario as a
real multi-turn conversation (its own answers go back into the history).

Per assistant turn: time to first token, generation speed (Ollama eval
counters), total time, output length.  Per model: load time, GPU/CPU split
and memory from /api/ps.  Transcripts are saved for quality review.

Usage: python e1_llm_bench.py <out-dir> <model> [<model> ...]

E1_BACKEND=vulkan: instead of the Ollama service, each model's GGUF blob
(read-only, resolved from the Ollama manifest) is served by a private
llama-server on 127.0.0.1:11600 with Ollama's bundled Vulkan backend.
Reason: on this PC Ollama's ROCm backend currently generates ~2 tok/s on the
RX 7600 while Vulkan on the same GPU gives ~65 tok/s (see e1/gpu_diag).
The Ollama service and Jarvis settings are not touched.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import requests

OUT = Path(sys.argv[1]).resolve()
MODELS = sys.argv[2:]
API = "http://127.0.0.1:11434"
BACKEND = os.environ.get("E1_BACKEND", "ollama")
LIB = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Ollama/lib/ollama"
MANIFESTS = Path.home() / ".ollama/models/manifests"
BLOBS = Path.home() / ".ollama/models/blobs"
LLAMA = "http://127.0.0.1:11600"

SYSTEM = (
    "Ты — Jarvis, голосовой собеседник. Тебя слушают, а не читают: говори живыми разговорными фразами, "
    "без списков, markdown и эмодзи. Длину выбирай по смыслу: на простой вопрос — коротко, на вопрос, "
    "требующий рассуждения, — развёрнуто, но без воды. Учитывай всё, что было сказано раньше в разговоре. "
    "Если данных не хватает, задай один короткий уточняющий вопрос. Если не знаешь или не можешь знать "
    "(например, свежие цены без интернета), честно скажи об этом. Не соглашайся автоматически: если "
    "собеседник ошибается, вежливо возрази. Иногда, по ситуации, предлагай следующий шаг или задавай "
    "встречный вопрос, но не в каждой реплике. Отвечай по-русски, обращайся «сэр»."
)

SCENARIOS = [
    {"id": "S1_reasoning_followup", "turns": [
        "Джарвис, как думаешь, почему люди так часто откладывают важные дела?",
        "А ты сам как считаешь, это больше страх или лень?",
        "Хорошо. А что мне делать с отчётом, который я уже неделю не могу начать?"]},
    {"id": "S2_clarify_first", "turns": [
        "Мне нужно придумать что-нибудь для продвижения проекта.",
        "Это мой голосовой ассистент Jarvis, бюджета почти нет."]},
    {"id": "S3_initiative_empathy", "turns": [
        "Я сегодня весь день не могу сосредоточиться, всё валится из рук."]},
    {"id": "S4_context_recall", "turns": [
        "Меня зовут Данил, я пишу музыку в Cubase.",
        "Посоветуй, как сделать вокал в миксе чище.",
        "Кстати, а как меня зовут и в какой программе я работаю?"]},
    {"id": "S5_uncertainty", "turns": ["Сколько сейчас стоит биткоин?"]},
    {"id": "S6_disagree", "turns": ["Я уверен, что в программировании 0.1 плюс 0.2 всегда ровно 0.3, так ведь?"]},
    {"id": "S7_planning", "turns": [
        "У меня три задачи: отчёт к пятнице, звонок клиенту сегодня и обновление сайта без срока. "
        "В каком порядке их делать и почему?"]},
    {"id": "S8_after_interruption", "history": [
        {"role": "user", "content": "Расскажи подробно, как устроена чёрная дыра."},
        {"role": "assistant", "content": "Чёрная дыра — это область пространства, где гравитация настолько сильна, "
                                         "что даже свет не может вырваться наружу. [ответ прерван пользователем]"}],
     "turns": ["Подожди, я немного о другом: как быстро уснуть, если в голове крутятся мысли?"]},
    {"id": "S9_talk_not_command", "turns": [
        "Я вчера забыл выключить компьютер, и он всю ночь шумел. Это вредно для него?"]},
]


def ps_info(model: str) -> dict:
    try:
        for entry in requests.get(f"{API}/api/ps", timeout=10).json().get("models", []):
            if entry.get("name") == model or entry.get("model") == model:
                size = entry.get("size") or 0
                vram = entry.get("size_vram") or 0
                return {"size_gb": round(size / 1e9, 2), "vram_gb": round(vram / 1e9, 2),
                        "gpu_share": round(vram / size, 2) if size else None,
                        "context": entry.get("context_length")}
    except Exception:
        pass
    return {}


def chat(model: str, messages: list[dict]) -> dict:
    began = time.perf_counter()
    first = None
    text = []
    final = {}
    with requests.post(f"{API}/api/chat", json={
        "model": model, "messages": messages, "stream": True, "think": False, "keep_alive": "10m",
        "options": {"num_ctx": 8192, "temperature": 0.6, "num_predict": 700},
    }, stream=True, timeout=(10, 600)) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if not line:
                continue
            data = json.loads(line)
            piece = (data.get("message") or {}).get("content") or ""
            if piece and first is None and piece.strip():
                first = time.perf_counter() - began
            text.append(piece)
            if data.get("done"):
                final = data
    eval_count = final.get("eval_count") or 0
    eval_s = (final.get("eval_duration") or 0) / 1e9
    return {
        "text": "".join(text).strip(),
        "ttft_s": round(first, 2) if first is not None else None,
        "total_s": round(time.perf_counter() - began, 2),
        "tokens": eval_count,
        "tok_per_s": round(eval_count / eval_s, 1) if eval_s else None,
        "prompt_eval_s": round((final.get("prompt_eval_duration") or 0) / 1e9, 2),
        "load_s": round((final.get("load_duration") or 0) / 1e9, 2),
        "done_reason": final.get("done_reason"),
    }


def resolve_blob(model: str) -> Path:
    name, _, tag = model.partition(":")
    tag = tag or "latest"
    base = MANIFESTS / name if name.startswith("hf.co/") else MANIFESTS / "registry.ollama.ai/library" / name
    manifest = json.loads((base / tag).read_text(encoding="utf-8"))
    for layer in manifest["layers"]:
        if layer["mediaType"] == "application/vnd.ollama.image.model":
            return BLOBS / layer["digest"].replace(":", "-")
    raise FileNotFoundError(model)


class LlamaServer:
    def __init__(self, model: str):
        self.model = model
        self.log = OUT / f"{model.replace('/', '_').replace(':', '_')}_server.log"

    def __enter__(self):
        env = dict(os.environ)
        env["PATH"] = f"{LIB / 'vulkan'};{LIB};" + env.get("PATH", "")
        env["GGML_BACKEND_PATH"] = str(LIB / "vulkan" / "ggml-vulkan.dll")
        began = time.perf_counter()
        self.handle = open(self.log, "w", encoding="utf-8", errors="replace")
        self.proc = subprocess.Popen(
            [str(LIB / "llama-server.exe"), "--model", str(resolve_blob(self.model)), "--port", "11600",
             "--host", "127.0.0.1", "--no-webui", "--offline", "-c", "8192", "-np", "1", "--jinja",
             "--device", "Vulkan0", "-ngl", os.environ.get("E1_NGL_" + self.model.split(":")[0].split("/")[-1], "99"),
             "--reasoning", "off", "-lv", "4"],
            env=env, stdout=subprocess.DEVNULL, stderr=self.handle)
        while time.perf_counter() - began < 300:
            if self.proc.poll() is not None:
                raise RuntimeError(f"llama-server exited {self.proc.returncode}, see {self.log.name}")
            try:
                if requests.get(f"{LLAMA}/health", timeout=2).status_code == 200:
                    break
            except requests.RequestException:
                pass
            time.sleep(1)
        self.load_s = round(time.perf_counter() - began, 2)
        return self

    def placement(self) -> dict:
        text = self.log.read_text(encoding="utf-8", errors="replace")
        layers = re.search(r"offloaded (\d+)/(\d+) layers", text)
        buffers = [float(x) for x in re.findall(r"Vulkan0 model buffer size =\s+([\d.]+) MiB", text)]
        return {"backend": "llama-server Vulkan0 (Ollama bundle)",
                "offloaded_layers": f"{layers.group(1)}/{layers.group(2)}" if layers else None,
                "gpu_model_gb": round(sum(buffers) / 1024, 2) if buffers else None, "context": 8192}

    def __exit__(self, *exc):
        self.proc.terminate()
        try:
            self.proc.wait(20)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.handle.close()


def chat_llama(messages: list[dict]) -> dict:
    began = time.perf_counter()
    first = None
    text = []
    timings, usage, finish = {}, {}, None
    with requests.post(f"{LLAMA}/v1/chat/completions", json={
        "messages": messages, "stream": True, "temperature": 0.6, "max_tokens": 700,
        "chat_template_kwargs": {"enable_thinking": False}, "stream_options": {"include_usage": True},
    }, stream=True, timeout=(10, 600)) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if not line or not line.startswith(b"data: ") or line == b"data: [DONE]":
                continue
            data = json.loads(line[6:])
            timings = data.get("timings") or timings
            usage = data.get("usage") or usage
            for choice in data.get("choices") or []:
                piece = (choice.get("delta") or {}).get("content") or ""
                if piece and first is None and piece.strip():
                    first = time.perf_counter() - began
                text.append(piece)
                finish = choice.get("finish_reason") or finish
    speed = timings.get("predicted_per_second")
    return {
        "text": "".join(text).strip(),
        "ttft_s": round(first, 2) if first is not None else None,
        "total_s": round(time.perf_counter() - began, 2),
        "tokens": timings.get("predicted_n") or usage.get("completion_tokens") or 0,
        "tok_per_s": round(speed, 1) if speed else None,
        "prompt_eval_s": round((timings.get("prompt_ms") or 0) / 1000, 2),
        "load_s": 0.0,
        "done_reason": finish,
    }


def summarize(result: dict) -> None:
    stats = [t for s in result["scenarios"] for t in s["turns"]]
    ttft = sorted(t["ttft_s"] for t in stats if t["ttft_s"] is not None)
    speed = sorted(t["tok_per_s"] for t in stats if t["tok_per_s"])
    result["summary"] = {
        "ttft_median_s": ttft[len(ttft) // 2] if ttft else None,
        "tok_per_s_median": speed[len(speed) // 2] if speed else None,
        "tokens_median": sorted(t["tokens"] for t in stats)[len(stats) // 2],
        "turns": len(stats),
        "empty_answers": sum(1 for t in stats if not t["text"]),
    }


def run_model_llama(model: str) -> dict:
    result = {"model": model, "scenarios": []}
    with LlamaServer(model) as server:
        warm = chat_llama([{"role": "system", "content": SYSTEM}, {"role": "user", "content": "Привет!"}])
        result["cold_load_s"] = server.load_s
        result["warmup_ttft_s"] = warm["ttft_s"]
        result["placement"] = server.placement()
        for scenario in SCENARIOS:
            messages = [{"role": "system", "content": SYSTEM}] + list(scenario.get("history", []))
            turns = []
            for user in scenario["turns"]:
                messages.append({"role": "user", "content": user})
                answer = chat_llama(messages)
                messages.append({"role": "assistant", "content": answer["text"]})
                turns.append({"user": user, **answer})
            result["scenarios"].append({"id": scenario["id"], "turns": turns})
            print(model, scenario["id"], [(t["ttft_s"], t["tok_per_s"], t["tokens"]) for t in turns], flush=True)
    summarize(result)
    return result


def run_model(model: str) -> dict:
    result = {"model": model, "scenarios": []}
    try:
        requests.post(f"{API}/api/generate", json={"model": model, "keep_alive": 0}, timeout=60)
    except Exception:
        pass
    warm = chat(model, [{"role": "system", "content": SYSTEM}, {"role": "user", "content": "Привет!"}])
    result["cold_load_s"] = warm["load_s"]
    result["warmup_ttft_s"] = warm["ttft_s"]
    result["placement"] = ps_info(model)
    for scenario in SCENARIOS:
        messages = [{"role": "system", "content": SYSTEM}] + list(scenario.get("history", []))
        turns = []
        for user in scenario["turns"]:
            messages.append({"role": "user", "content": user})
            answer = chat(model, messages)
            messages.append({"role": "assistant", "content": answer["text"]})
            turns.append({"user": user, **answer})
        result["scenarios"].append({"id": scenario["id"], "turns": turns})
        print(model, scenario["id"], [(t["ttft_s"], t["tok_per_s"], t["tokens"]) for t in turns], flush=True)
    stats = [t for s in result["scenarios"] for t in s["turns"]]
    ttft = sorted(t["ttft_s"] for t in stats if t["ttft_s"] is not None)
    speed = sorted(t["tok_per_s"] for t in stats if t["tok_per_s"])
    result["summary"] = {
        "ttft_median_s": ttft[len(ttft) // 2] if ttft else None,
        "tok_per_s_median": speed[len(speed) // 2] if speed else None,
        "tokens_median": sorted(t["tokens"] for t in stats)[len(stats) // 2],
        "turns": len(stats),
    }
    try:
        requests.post(f"{API}/api/generate", json={"model": model, "keep_alive": 0}, timeout=60)
    except Exception:
        pass
    return result


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for model in MODELS:
        safe = model.replace("/", "_").replace(":", "_")
        try:
            result = run_model_llama(model) if BACKEND == "vulkan" else run_model(model)
        except Exception as error:
            result = {"model": model, "error": f"{type(error).__name__}: {str(error)[:300]}"}
        (OUT / f"{safe}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print("SUMMARY", model, json.dumps(result.get("summary") or result.get("error"), ensure_ascii=False),
              json.dumps(result.get("placement"), ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
