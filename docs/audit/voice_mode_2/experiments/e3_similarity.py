"""E3 voice-identity scores for every synthesized sample (isolated venv).

Independent speaker encoder: WeSpeaker ResNet34 (VoxCeleb) via sherpa-onnx —
not the XTTS encoder, so an XTTS clone is not graded by its own network.
Reference: mean embedding of 24 random Fish Jarvis phrases (read-only).
Ceiling: held-out Fish phrases.  Also median F0 (pitch).

Usage: python e3_similarity.py <repo-root> <samples-dir> <out.json>
"""

from __future__ import annotations

import json
import random
import sys
from collections import defaultdict
from pathlib import Path

import librosa
import numpy as np
import sherpa_onnx

ROOT = Path(sys.argv[1]).resolve()
SAMPLES = Path(sys.argv[2]).resolve()
OUT = Path(sys.argv[3]).resolve()

config = sherpa_onnx.SpeakerEmbeddingExtractorConfig(
    model=str(ROOT / ".research/models/speaker/wespeaker_en_voxceleb_resnet34.onnx"), num_threads=4)
extractor = sherpa_onnx.SpeakerEmbeddingExtractor(config)


def embed(path: Path):
    audio, _ = librosa.load(str(path), sr=16000, mono=True)
    stream = extractor.create_stream()
    stream.accept_waveform(16000, audio)
    stream.input_finished()
    vec = np.array(extractor.compute(stream))
    return vec / (np.linalg.norm(vec) + 1e-9)


def f0(path: Path):
    y, sr = librosa.load(str(path), sr=16000, mono=True)
    values, voiced, _ = librosa.pyin(y, fmin=60, fmax=400, sr=sr)
    values = values[~np.isnan(values)]
    return float(np.median(values)) if len(values) else None


def main() -> int:
    random.seed(7)
    phrases = sorted((ROOT / "data/Bible/.internal/audio/library/phrases").glob("*.wav"))
    ref = random.sample(phrases, 24)
    held = random.sample([p for p in phrases if p not in ref], 10)
    centroid = np.mean([embed(p) for p in ref], axis=0)
    centroid /= np.linalg.norm(centroid)
    groups = defaultdict(list)
    for path in held:
        groups["fish_library_heldout"].append(path)
    for path in sorted(SAMPLES.glob("*.wav")):
        engine = path.stem.rsplit("_p", 1)[0]
        groups[engine].append(path)
    for path in sorted((ROOT / "backend/voice_engine/sound").glob("*.wav"))[:8]:
        groups["film_clips_voice_engine_sound"].append(path)
    rows = []
    for engine, paths in groups.items():
        cos = [float(embed(p) @ centroid) for p in paths]
        pitches = [x for x in (f0(p) for p in paths) if x]
        rows.append({"engine": engine, "n": len(paths), "cos_mean": round(float(np.mean(cos)), 3),
                     "cos_min": round(float(np.min(cos)), 3),
                     "f0_median_hz": round(float(np.median(pitches)), 1) if pitches else None})
    rows.sort(key=lambda r: -r["cos_mean"])
    OUT.write_text(json.dumps({"encoder": "wespeaker_en_voxceleb_resnet34 (sherpa-onnx)",
                               "reference": "mean of 24 Fish Jarvis phrases", "rows": rows},
                              ensure_ascii=False, indent=2), encoding="utf-8")
    for row in rows:
        print(json.dumps(row, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
