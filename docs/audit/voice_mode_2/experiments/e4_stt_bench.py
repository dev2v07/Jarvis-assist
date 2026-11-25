"""E4: local Russian STT on identical audio (isolated .research venv).

Test set: Jarvis voice responses with their exact texts (catalog
questions.json), copied/resampled into .research/e4_audio; plus the same
clips with noise (SNR 10 dB).  Originals are only read.
Engines: Vosk small (Jarvis model dir, read-only), faster-whisper
tiny/base/small (local HF cache), GigaAM v3 (onnx-asr), T-one (onnx-asr).

Note: the voice is synthetic (Fish) - real human speech is NOT covered here.

Usage: python e4_stt_bench.py <repo-root> <out-dir> [engine ...]
"""

from __future__ import annotations

import json
import random
import re
import sys
import time
from pathlib import Path

import numpy as np
import psutil
import soundfile as sf

ROOT = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]).resolve()
ENGINES = sys.argv[3:] or ["vosk_small", "whisper_tiny", "whisper_base", "whisper_small", "gigaam_v3_ctc",
                           "gigaam_v3_e2e_rnnt", "t_one"]
AUDIO = ROOT / ".research" / "e4_audio"


def normalize(text: str) -> str:
    text = text.lower().replace("ё", "е")
    text = re.sub(r"[^a-zа-я0-9\s-]", " ", text)
    return " ".join(text.replace("-", " ").split())


def build_set(n: int = 50):
    import librosa

    catalog = json.loads((ROOT / "data/Bible/.internal/sources/voice_responses/questions.json").read_text(encoding="utf-8"))
    pairs = []
    for intent in catalog["intents"]:
        for response in intent.get("responses", []):
            text, wav = response.get("text") or "", response.get("wav") or ""
            path = ROOT / "data/Bible/.internal/audio/responses" / wav
            if not text or not wav or re.search(r"[0-9a-zA-Z]", text) or not path.is_file():
                continue
            duration = float(response.get("duration") or 0)
            if 2.0 <= duration <= 12.0:
                pairs.append((text, path))
    random.seed(5)
    chosen = random.sample(pairs, n)
    AUDIO.mkdir(parents=True, exist_ok=True)
    items = []
    rng = np.random.default_rng(3)
    for index, (text, path) in enumerate(chosen):
        audio, rate = librosa.load(str(path), sr=16000, mono=True)
        clean = AUDIO / f"{index:03d}_clean.wav"
        sf.write(str(clean), audio, 16000)
        power = float(np.mean(audio ** 2)) or 1e-9
        noise = rng.normal(0, np.sqrt(power / (10 ** (10 / 10))), size=audio.shape).astype("float32")
        noisy = AUDIO / f"{index:03d}_noise10db.wav"
        sf.write(str(noisy), np.clip(audio + noise, -1, 1), 16000)
        items.append({"text": text, "clean": str(clean), "noisy": str(noisy), "seconds": round(len(audio) / 16000, 2)})
    (AUDIO / "set.json").write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    return items


def engine_factory(name: str):
    if name == "vosk_small":
        from vosk import KaldiRecognizer, Model, SetLogLevel

        SetLogLevel(-1)
        model = Model(str(ROOT / "backend" / "voice_engine" / "model_small"))

        def run(path):
            audio, _ = sf.read(path, dtype="int16")
            recognizer = KaldiRecognizer(model, 16000)
            recognizer.AcceptWaveform(audio.tobytes())
            return json.loads(recognizer.FinalResult()).get("text", "")
        return run, "streaming (partials), 16 kHz, CPU"
    if name.startswith("whisper_"):
        from faster_whisper import WhisperModel

        size = name.split("_", 1)[1]
        model = WhisperModel(size, device="cpu", compute_type="int8", local_files_only=True, cpu_threads=6)

        def run(path):
            segments, _ = model.transcribe(path, language="ru", beam_size=1, vad_filter=False)
            return " ".join(s.text for s in segments)
        return run, "segment-based (no native streaming), CPU int8, 6 threads"
    if name.startswith("gigaam") or name == "t_one":
        import onnx_asr

        model_id = {"gigaam_v3_ctc": "gigaam-v3-ctc", "gigaam_v3_e2e_rnnt": "gigaam-v3-e2e-rnnt",
                    "t_one": "t-tech/t-one"}[name]
        model = onnx_asr.load_model(model_id)

        def run(path):
            return model.recognize(path)
        note = "T-one: streaming CTC model (onnx-asr runs it offline)" if name == "t_one" else "offline, ONNX CPU"
        return run, note
    raise ValueError(name)


def main() -> int:
    import jiwer

    OUT.mkdir(parents=True, exist_ok=True)
    set_file = AUDIO / "set.json"
    items = json.loads(set_file.read_text(encoding="utf-8")) if set_file.exists() else build_set()
    results = []
    for name in ENGINES:
        entry = {"engine": name}
        try:
            began = time.perf_counter()
            run, note = engine_factory(name)
            entry["load_s"] = round(time.perf_counter() - began, 2)
            entry["note"] = note
            run(items[0]["clean"])  # warm-up
            for condition in ("clean", "noisy"):
                refs, hyps, seconds, spent = [], [], 0.0, 0.0
                for item in items:
                    began = time.perf_counter()
                    hyp = run(item[condition])
                    spent += time.perf_counter() - began
                    refs.append(normalize(item["text"]))
                    hyps.append(normalize(hyp))
                    seconds += item["seconds"]
                entry[f"wer_{condition}"] = round(jiwer.wer(refs, hyps) * 100, 2)
                entry[f"rtf_{condition}"] = round(spent / seconds, 3)
                entry[f"examples_{condition}"] = [{"ref": r, "hyp": h} for r, h in list(zip(refs, hyps))[:4]]
            entry["rss_mb"] = round(psutil.Process().memory_info().rss / 1024 / 1024, 1)
        except Exception as error:
            entry["error"] = f"{type(error).__name__}: {str(error)[:300]}"
        results.append(entry)
        print(json.dumps({k: v for k, v in entry.items() if not k.startswith("examples")}, ensure_ascii=False), flush=True)
        (OUT / "e4_stt.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
