"""Stage 8 check in the Jarvis env: GigaAM loads and transcribes real speech."""

import os
import sys
import time
from pathlib import Path

import librosa
import numpy as np

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "backend"))
os.environ["JARVIS_STT_FINAL"] = "gigaam"
from voice_engine.stt_final import FINAL_STT  # noqa: E402

samples = sorted((ROOT / "docs/audit/voice_mode_2/bench/samples").glob("q_*.wav"))[:5]
began = time.perf_counter()
FINAL_STT._warm()
print("load_s", round(time.perf_counter() - began, 1), "error", FINAL_STT.last_error or "-", flush=True)
for path in samples:
    audio, _ = librosa.load(str(path), sr=16000, mono=True)
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()
    text = FINAL_STT.transcribe(pcm)
    print(f"{path.name}: {text!r} ({FINAL_STT.last_ms} ms, audio {len(audio) / 16000:.1f} s)", flush=True)
