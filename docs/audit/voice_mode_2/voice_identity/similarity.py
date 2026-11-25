"""Objective voice-identity comparison on EXISTING audio only (no synthesis).

Speaker embedding: the XTTS-v2 speaker encoder already on disk (the same
network XTTS uses to clone a voice), cosine similarity against the mean
embedding of Fish-generated Jarvis phrases.  Pitch: median F0 (librosa pyin).
Read-only: audio files are only read.

Usage: python similarity.py <repo-root> <samples-dir> <out.json>
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
SAMPLES = Path(sys.argv[2]).resolve()
OUT = Path(sys.argv[3]).resolve()


def main() -> int:
    import numpy as np
    import torch
    from TTS.tts.configs.xtts_config import XttsConfig
    from TTS.tts.models.xtts import Xtts
    import os

    model_dir = Path(os.environ["LOCALAPPDATA"]) / "tts" / "tts_models--multilingual--multi-dataset--xtts_v2"
    config = XttsConfig()
    config.load_json(str(model_dir / "config.json"))
    model = Xtts.init_from_config(config)
    model.load_checkpoint(config, checkpoint_dir=str(model_dir), use_deepspeed=False)
    model.eval()

    def embed(path: Path):
        with torch.no_grad():
            _latent, emb = model.get_conditioning_latents(audio_path=[str(path)])
        vec = emb.squeeze().cpu().numpy()
        return vec / (np.linalg.norm(vec) + 1e-9)

    def pitch(path: Path):
        try:
            import librosa

            y, sr = librosa.load(str(path), sr=16000, mono=True)
            f0, voiced, _ = librosa.pyin(y, fmin=60, fmax=400, sr=sr)
            f0 = f0[voiced] if voiced is not None else f0
            f0 = f0[~np.isnan(f0)]
            return round(float(np.median(f0)), 1) if len(f0) else None
        except Exception:
            return None

    random.seed(7)
    phrases = sorted((ROOT / "data/Bible/.internal/audio/library/phrases").glob("*.wav"))
    fish_ref = random.sample(phrases, 24)
    fish_held = random.sample([p for p in phrases if p not in fish_ref], 8)
    fish_vecs = [embed(p) for p in fish_ref]
    centroid = np.mean(fish_vecs, axis=0)
    centroid /= np.linalg.norm(centroid)

    def score(path: Path) -> dict:
        vec = embed(path)
        return {"cos_to_fish": round(float(vec @ centroid), 3), "median_f0_hz": pitch(path)}

    report = {"method": "XTTS-v2 speaker encoder, cosine to mean of 24 Fish phrases", "rows": []}
    groups = {
        "fish_heldout (другие фразы Fish — потолок сходства)": fish_held,
        "фильмовые клипы (voice_engine/sound)": random.sample(sorted((ROOT / "backend/voice_engine/sound").glob("*.wav")), 6),
        "онбординг (Fish)": sorted((ROOT / "frontend/assets/onboarding_voice").glob("*.wav"))[:4],
        "xtts_cpu (клон по «Да сэр.wav»)": sorted(SAMPLES.glob("xtts_cpu_*.wav")),
        "silero_v3 (aidar)": sorted(SAMPLES.glob("silero_v3_*.wav")),
        "sapi_irina": sorted(SAMPLES.glob("sapi_irina_*.wav")),
    }
    for label, paths in groups.items():
        scores = [score(p) for p in paths]
        cos = [s["cos_to_fish"] for s in scores]
        f0 = [s["median_f0_hz"] for s in scores if s["median_f0_hz"]]
        row = {"group": label, "n": len(paths),
               "cos_mean": round(float(np.mean(cos)), 3) if cos else None,
               "cos_min": round(float(np.min(cos)), 3) if cos else None,
               "f0_median_hz": round(float(np.median(f0)), 1) if f0 else None}
        report["rows"].append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)
    report["fish_reference_f0_hz"] = round(float(np.median([x for x in (pitch(p) for p in fish_ref[:10]) if x])), 1)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("fish reference f0:", report["fish_reference_f0_hz"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
