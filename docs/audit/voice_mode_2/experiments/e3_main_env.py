"""E3 (part 1, Jarvis main env, read-only use of existing engines).

  fish      - the same test phrases through Fish Audio exactly as configured
              (whole-file request = current Jarvis) and through Fish's HTTP
              streaming option (latency="balanced") to measure first audio.
              Fish config/profile are NOT changed; requests reuse the key.
  xtts_fish - Coqui XTTS cloning from a reference assembled from existing
              Fish Jarvis phrases (copied into .research, originals untouched).

Usage: python e3_main_env.py <repo-root> <out-dir> fish|xtts_fish
"""

from __future__ import annotations

import io
import json
import os
import random
import sys
import time
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]).resolve()
MODE = sys.argv[3]
SAMPLES = OUT / "samples"
SAMPLES.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / "backend"))

PHRASES = json.loads((Path(__file__).with_name("e3_phrases.json")).read_text(encoding="utf-8"))


def load_env():
    env = ROOT / "backend" / "config" / ".env"
    for raw in env.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def fish():
    import requests
    import soundfile as sf
    from voice_engine.voice_models import VoiceModelManager

    manager = VoiceModelManager(ROOT / "backend")
    api_key, reference_id, model = manager._fish_config("jarvis")
    results = []
    for item in PHRASES:
        name, text = item["name"], item["text"]
        row = {"name": name, "chars": len(text)}
        # 1) exactly the Jarvis call
        began = time.perf_counter()
        audio_bytes = manager.synthesize_fish(text, profile="jarvis")
        row["whole_file_s"] = round(time.perf_counter() - began, 2)
        audio, rate = sf.read(io.BytesIO(audio_bytes), dtype="float32")
        row["audio_s"] = round(len(audio) / rate, 2)
        sf.write(str(SAMPLES / f"fish_{name}.wav"), audio, rate)
        # 2) streaming response, low-latency mode (same voice, same key)
        began = time.perf_counter()
        first = None
        size = 0
        with requests.post(
            "https://api.fish.audio/v1/tts",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json", "model": model},
            json={"text": text, "reference_id": reference_id, "format": "pcm", "sample_rate": 44100,
                  "latency": "balanced"},
            stream=True, timeout=(8, 60),
        ) as response:
            response.raise_for_status()
            for chunk in response.iter_content(chunk_size=4096):
                if chunk and first is None:
                    first = time.perf_counter() - began
                size += len(chunk)
        row["stream_first_audio_s"] = round(first, 2) if first is not None else None
        row["stream_total_s"] = round(time.perf_counter() - began, 2)
        row["stream_bytes"] = size
        results.append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)
    return {"engine": "fish_audio", "model": model, "rows": results}


def build_fish_reference() -> Path:
    import numpy as np
    import soundfile as sf

    target = ROOT / ".research" / "fish_reference_24s.wav"
    if target.exists():
        return target
    random.seed(11)
    pool = sorted((ROOT / "data/Bible/.internal/audio/library/phrases").glob("*.wav"))
    random.shuffle(pool)
    chunks, total = [], 0.0
    for path in pool:
        audio, rate = sf.read(str(path), dtype="float32")
        seconds = len(audio) / rate
        if 3.0 <= seconds <= 9.0:
            chunks.append(audio)
            chunks.append(np.zeros(int(rate * 0.3), dtype="float32"))
            total += seconds
        if total >= 24.0:
            break
    sf.write(str(target), np.concatenate(chunks), rate)
    return target


def xtts_fish():
    import numpy as np
    import soundfile as sf
    import torch
    from TTS.api import TTS

    reference = build_fish_reference()
    began = time.perf_counter()
    tts = TTS("tts_models/multilingual/multi-dataset/xtts_v2")
    load_s = round(time.perf_counter() - began, 2)
    rows = []
    tts.tts(text="Проверка.", speaker_wav=str(reference), language="ru")  # warm-up
    for item in PHRASES:
        name, text = item["name"], item["text"]
        began = time.perf_counter()
        wav = tts.tts(text=text, speaker_wav=str(reference), language="ru")
        synth = time.perf_counter() - began
        audio = np.asarray(wav, dtype="float32")
        sf.write(str(SAMPLES / f"xtts_fishref_{name}.wav"), audio, 24000)
        row = {"name": name, "synth_s": round(synth, 2), "audio_s": round(len(audio) / 24000, 2)}
        row["rtf"] = round(row["synth_s"] / row["audio_s"], 2)
        rows.append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)
    return {"engine": "xtts_v2_cpu_fish_reference", "load_s": load_s, "reference_seconds": 24, "rows": rows}


if __name__ == "__main__":
    load_env()
    result = fish() if MODE == "fish" else xtts_fish()
    (OUT / f"e3_{MODE}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
