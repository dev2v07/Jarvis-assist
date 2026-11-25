"""Offline TTS measurements for Jarvis Voice (no network, nothing downloaded).

One engine per process run, so memory numbers are not mixed:
    python tts_bench.py <engine> <repo-root> <out-dir>
engines: silero_v3 | xtts_cpu | xtts_cpu_stream | sapi_irina

Measures per sentence: synthesis time, time to first audio chunk (streaming
engines), audio duration, real-time factor (synth/audio, < 1 = faster than
speech), plus model load time and process memory (RSS) after load / peak.
Audio is written to <out-dir>/samples for listening; nothing is played.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ENGINE = sys.argv[1]
ROOT = Path(sys.argv[2]).resolve()
OUT = Path(sys.argv[3]).resolve()
SAMPLES = OUT / "samples"
SAMPLES.mkdir(parents=True, exist_ok=True)
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

SENTENCES = [
    ("short", "Да, сэр. Слушаю вас."),
    ("medium", "Небо кажется голубым, потому что воздух сильнее рассеивает коротковолновый синий свет."),
    ("long", "Если коротко, люди откладывают важные дела не из лени, а потому что такие задачи вызывают "
             "тревогу и неопределённость. Мозг выбирает то, что приносит облегчение прямо сейчас. "
             "Хотите, разберём вашу конкретную задачу?"),
]


def rss_mb() -> float:
    import psutil

    return round(psutil.Process().memory_info().rss / 1024 / 1024, 1)


def save(name: str, audio, rate: int) -> None:
    import numpy as np
    import soundfile as sf

    sf.write(str(SAMPLES / f"{ENGINE}_{name}.wav"), np.asarray(audio, dtype="float32"), int(rate))


def bench_silero():
    import torch

    torch.set_num_threads(max(1, (os.cpu_count() or 4) // 2))
    # torch cannot open a path with Cyrillic letters on Windows: SILERO_MODEL may give the 8.3 short path.
    path = Path(os.environ.get("SILERO_MODEL") or Path.home() / ".cache" / "torch" / "hub" / "snakers4_silero-models_master" / "src" / "silero" / "model" / "ru_v3.pt")
    started = time.perf_counter()
    model = torch.package.PackageImporter(str(path)).load_pickle("tts_models", "model")
    model.to(torch.device("cpu"))
    load_s = time.perf_counter() - started
    rate = 48000

    def synth(text):
        return model.apply_tts(text=text, speaker="aidar", sample_rate=rate).numpy(), rate

    return load_s, synth, None


def bench_xtts(stream: bool):
    import torch
    from TTS.tts.configs.xtts_config import XttsConfig
    from TTS.tts.models.xtts import Xtts

    torch.set_num_threads(max(1, (os.cpu_count() or 4) // 2))
    model_dir = Path(os.environ.get("LOCALAPPDATA", "")) / "tts" / "tts_models--multilingual--multi-dataset--xtts_v2"
    speaker = ROOT / "backend" / "voice_engine" / "sound" / "Да сэр.wav"
    started = time.perf_counter()
    config = XttsConfig()
    config.load_json(str(model_dir / "config.json"))
    model = Xtts.init_from_config(config)
    model.load_checkpoint(config, checkpoint_dir=str(model_dir), use_deepspeed=False)
    model.eval()
    latent, embedding = model.get_conditioning_latents(audio_path=[str(speaker)])
    load_s = time.perf_counter() - started
    rate = 24000

    def synth(text):
        out = model.inference(text, "ru", latent, embedding, temperature=0.7)
        return out["wav"], rate

    def synth_stream(text):
        import numpy as np

        first = None
        chunks = []
        began = time.perf_counter()
        for chunk in model.inference_stream(text, "ru", latent, embedding, stream_chunk_size=20):
            if first is None:
                first = time.perf_counter() - began
            chunks.append(chunk.cpu().numpy())
        return np.concatenate(chunks), rate, first

    return load_s, synth, synth_stream if stream else None


def bench_xtts_api():
    """Exactly the production call: voice_engine.tts.synthesize(model_id="jarvis")."""
    sys.path.insert(0, str(ROOT / "backend"))
    from voice_engine import tts

    started = time.perf_counter()
    tts._get_tts()  # load the model (counted as load time)
    load_s = time.perf_counter() - started

    def synth(text):
        return tts.synthesize(text, model_id="jarvis")

    return load_s, synth, None

def bench_sapi():
    import tempfile

    import soundfile as sf
    import win32com.client

    started = time.perf_counter()
    voice = win32com.client.Dispatch("SAPI.SpVoice")
    for token in voice.GetVoices():
        if "Irina" in token.GetDescription():
            voice.Voice = token
            break
    load_s = time.perf_counter() - started

    def synth(text):
        path = Path(tempfile.mkdtemp()) / "sapi.wav"
        stream = win32com.client.Dispatch("SAPI.SpFileStream")
        stream.Open(str(path), 3)
        voice.AudioOutputStream = stream
        voice.Speak(text)
        stream.Close()
        audio, rate = sf.read(str(path), dtype="float32")
        return audio, rate

    return load_s, synth, None


def main() -> int:
    import psutil  # noqa: F401  (fail early if missing)

    base_rss = rss_mb()
    if ENGINE == "silero_v3":
        load_s, synth, stream = bench_silero()
    elif ENGINE == "xtts_cpu":
        load_s, synth, stream = bench_xtts_api()
    elif ENGINE == "xtts_cpu_stream":
        load_s, synth, stream = bench_xtts(ENGINE == "xtts_cpu_stream")
    elif ENGINE == "sapi_irina":
        load_s, synth, stream = bench_sapi()
    else:
        raise SystemExit(f"unknown engine {ENGINE}")
    result = {"engine": ENGINE, "load_s": round(load_s, 2), "rss_base_mb": base_rss,
              "rss_after_load_mb": rss_mb(), "sentences": []}
    # warm-up (first call often slower); not reported as a sentence
    try:
        synth("Проверка.")
    except Exception as error:
        result["error"] = f"{type(error).__name__}: {str(error)[:200]}"
    for name, text in SENTENCES:
        entry = {"name": name, "chars": len(text)}
        try:
            began = time.perf_counter()
            if stream is not None:
                audio, rate, first = stream(text)
                entry["first_chunk_s"] = round(first, 2)
            else:
                audio, rate = synth(text)
            entry["synth_s"] = round(time.perf_counter() - began, 2)
            entry["audio_s"] = round(len(audio) / float(rate), 2)
            entry["rtf"] = round(entry["synth_s"] / entry["audio_s"], 2) if entry["audio_s"] else None
            save(name, audio, rate)
        except Exception as error:
            entry["error"] = f"{type(error).__name__}: {str(error)[:200]}"
        result["sentences"].append(entry)
        print(json.dumps(entry, ensure_ascii=False), flush=True)
    result["rss_peak_mb"] = rss_mb()
    (OUT / f"{ENGINE}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "sentences"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
