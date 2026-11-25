"""Generate the Jarvis-voice (Fish) WAVs for activation and the guided tour.

Texts come from frontend/features/activation.py (ACTIVATION_PHRASES and
TOUR_STEPS), so audio always matches what is on screen.  Output:
frontend/assets/onboarding_voice/<id>.wav + manifest.json (shipped with the
desktop client and therefore in the installer).  Only changed or missing
phrases are regenerated.  DRY RUN unless --apply.

    backend\\jarvis_env\\Scripts\\python.exe backend\\voice_engine\\generate_onboarding_wavs.py
    backend\\jarvis_env\\Scripts\\python.exe backend\\voice_engine\\generate_onboarding_wavs.py --apply
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "frontend"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from features.activation import ACTIVATION_PHRASES, TOUR_STEPS, tour_phrase_id  # noqa: E402

OUT_DIR = ROOT / "frontend" / "assets" / "onboarding_voice"
MANIFEST = OUT_DIR / "manifest.json"


def phrases() -> dict[str, str]:
    result = dict(ACTIVATION_PHRASES)
    for index, step in enumerate(TOUR_STEPS):
        result[tour_phrase_id(index)] = step[2]
    return result


def load_manifest() -> dict:
    try:
        return json.loads(MANIFEST.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"version": 1, "voice_profile": "fish_jarvis", "phrases": {}}


def save_manifest(manifest: dict) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tmp = MANIFEST.with_suffix(".tmp")
    tmp.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(MANIFEST)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    manifest = load_manifest()
    wanted = phrases()
    pending = {pid: text for pid, text in wanted.items()
               if (manifest["phrases"].get(pid) or {}).get("text") != text
               or not (OUT_DIR / str((manifest["phrases"].get(pid) or {}).get("file") or "-")).is_file()}
    print(f"TOTAL {len(wanted)} phrases; PENDING {len(pending)}, {sum(map(len, pending.values()))} chars", flush=True)
    if not args.apply:
        for pid, text in pending.items():
            print(f"  {pid}: {text}")
        print("DRY RUN: add --apply to generate.", flush=True)
        return 0
    import soundfile as sf
    from voice_engine.voice_models import VoiceModelManager

    manager = VoiceModelManager(ROOT / "backend")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    failures = 0
    for pid, text in pending.items():
        target = OUT_DIR / f"{pid}.wav"
        temp = OUT_DIR / f"{pid}.wav.part"
        try:
            audio = None
            for attempt in range(3):
                try:
                    audio = manager.synthesize_fish(text, profile="jarvis")
                    break
                except Exception:
                    if attempt == 2:
                        raise
                    time.sleep(3 * (attempt + 1))
            temp.write_bytes(audio)
            info = sf.info(str(temp))
            if info.duration <= 0:
                raise RuntimeError("empty wav")
            # Fish streams WAV with placeholder RIFF/data sizes (0xFFFFFFxx);
            # Windows PlaySound refuses such files silently.  Rewrite a
            # standard PCM16 header.
            data, rate = sf.read(str(temp), dtype="int16")
            sf.write(str(target), data, rate, subtype="PCM_16")
            temp.unlink(missing_ok=True)
            manifest["phrases"][pid] = {"text": text, "file": target.name, "duration": round(info.duration, 2)}
            save_manifest(manifest)
            print(f"OK {pid} {info.duration:.1f}s", flush=True)
        except Exception as error:
            failures += 1
            temp.unlink(missing_ok=True)
            print(f"FAILED {pid}: {type(error).__name__}: {str(error)[:160]}", flush=True)
    # drop entries for phrases that no longer exist (files are kept)
    manifest["phrases"] = {pid: entry for pid, entry in manifest["phrases"].items() if pid in wanted}
    save_manifest(manifest)
    print(f"DONE failures={failures} indexed={len(manifest['phrases'])}", flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
