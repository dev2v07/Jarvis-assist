"""E3 (part 2, isolated .research venv): Piper voices and Kokoro.

Measures load time, synthesis time, time to first audio chunk (streaming
API of each engine), RTF and process memory; writes WAVs for listening.
Usage: python e3_isolated.py <repo-root> <out-dir>
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import psutil
import soundfile as sf

ROOT = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]).resolve()
SAMPLES = OUT / "samples"
SAMPLES.mkdir(parents=True, exist_ok=True)
MODELS = ROOT / ".research" / "models"
PHRASES = json.loads((Path(__file__).with_name("e3_phrases.json")).read_text(encoding="utf-8"))


def rss_mb():
    return round(psutil.Process().memory_info().rss / 1024 / 1024, 1)


def bench_piper(voice: str) -> dict:
    from piper import PiperVoice

    model = MODELS / "piper" / "ru" / "ru_RU" / voice / "medium" / f"ru_RU-{voice}-medium.onnx"
    began = time.perf_counter()
    piper = PiperVoice.load(str(model))
    load_s = time.perf_counter() - began
    rate = piper.config.sample_rate
    rows = []
    list(piper.synthesize("Проверка."))  # warm-up
    for item in PHRASES:
        began = time.perf_counter()
        first = None
        parts = []
        for chunk in piper.synthesize(item["text"]):
            if first is None:
                first = time.perf_counter() - began
            parts.append(chunk.audio_float_array)
        synth = time.perf_counter() - began
        audio = np.concatenate(parts)
        sf.write(str(SAMPLES / f"piper_{voice}_{item['name']}.wav"), audio, rate)
        rows.append({"name": item["name"], "first_chunk_s": round(first, 3), "synth_s": round(synth, 3),
                     "audio_s": round(len(audio) / rate, 2), "rtf": round(synth / (len(audio) / rate), 3)})
    return {"engine": f"piper_{voice}", "load_s": round(load_s, 2), "rss_mb": rss_mb(), "rows": rows}


def bench_kokoro() -> dict:
    import asyncio

    from kokoro_onnx import Kokoro

    began = time.perf_counter()
    kokoro = Kokoro(str(MODELS / "kokoro" / "kokoro-v1.0.onnx"), str(MODELS / "kokoro" / "voices-v1.0.bin"))
    load_s = time.perf_counter() - began
    voice = "am_michael"  # male English voice; Kokoro v1.0 has no Russian voices — Russian via espeak phonemes
    rows = []
    kokoro.create("Проверка.", voice=voice, lang="ru")  # warm-up

    async def stream(text):
        began = time.perf_counter()
        first = None
        parts = []
        rate = 24000
        async for samples, rate in kokoro.create_stream(text, voice=voice, lang="ru"):
            if first is None:
                first = time.perf_counter() - began
            parts.append(samples)
        return np.concatenate(parts), rate, first, time.perf_counter() - began

    for item in PHRASES:
        audio, rate, first, synth = asyncio.run(stream(item["text"]))
        sf.write(str(SAMPLES / f"kokoro_{voice}_{item['name']}.wav"), audio, rate)
        rows.append({"name": item["name"], "first_chunk_s": round(first, 3), "synth_s": round(synth, 3),
                     "audio_s": round(len(audio) / rate, 2), "rtf": round(synth / (len(audio) / rate), 3)})
    return {"engine": f"kokoro_v1.0_{voice}_ru_espeak", "load_s": round(load_s, 2), "rss_mb": rss_mb(), "rows": rows}


if __name__ == "__main__":
    which = sys.argv[3] if len(sys.argv) > 3 else "all"
    results = []
    if which in {"all", "piper"}:
        for voice in ("denis", "dmitri", "irina", "ruslan"):
            try:
                results.append(bench_piper(voice))
            except Exception as error:
                results.append({"engine": f"piper_{voice}", "error": f"{type(error).__name__}: {error}"[:300]})
            print(json.dumps(results[-1], ensure_ascii=False)[:600], flush=True)
    if which in {"all", "kokoro"}:
        try:
            results.append(bench_kokoro())
        except Exception as error:
            results.append({"engine": "kokoro", "error": f"{type(error).__name__}: {error}"[:300]})
        print(json.dumps(results[-1], ensure_ascii=False)[:600], flush=True)
    (OUT / f"e3_isolated_{which}.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
