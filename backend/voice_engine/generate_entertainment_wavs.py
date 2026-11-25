"""Pre-generate Fish Audio (Jarvis voice) WAVs for jokes, tales and recipes.

Fish Audio is a paid API, so this script is a DRY RUN unless ``--apply`` is
given.  It is resumable, never overwrites an existing WAV and records each
ready file in the entertainment catalog (``audio_status = AUDIO_READY``).

    python backend/voice_engine/generate_entertainment_wavs.py            # show plan + characters
    python backend/voice_engine/generate_entertainment_wavs.py --apply    # generate
    python backend/voice_engine/generate_entertainment_wavs.py --apply --limit 5
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

CATALOG = ROOT / "data/Bible/.internal/sources/knowledge3/entertainment/catalog.json"
AUDIO_DIR = ROOT / "data/Bible/.internal/audio/library/knowledge3/entertainment"


def entries(catalog: dict):
    """Yield (record, id, text) for every speakable item/variant."""
    for item in catalog.get("items", []):
        variants = item.get("response_variations") or []
        if variants:
            for variant in variants:
                yield variant, variant["variant_id"], variant["text"]
        elif item.get("answer"):
            yield item, item["id"], item["answer"]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="really call Fish Audio (paid)")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    pending = [
        (record, item_id, text) for record, item_id, text in entries(catalog)
        if record.get("audio_status") != "AUDIO_READY"
    ]
    if args.limit:
        pending = pending[: args.limit]
    chars = sum(len(text) for _r, _i, text in pending)
    print(f"PENDING {len(pending)} items, {chars} characters", flush=True)
    if not args.apply:
        for _record, item_id, text in pending:
            print(f"  {item_id}: {len(text)} chars", flush=True)
        print("DRY RUN: nothing generated. Add --apply to call Fish Audio.", flush=True)
        return 0

    import soundfile as sf
    from voice_engine.voice_models import VoiceModelManager

    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    manager = VoiceModelManager(ROOT / "backend")
    generated = 0
    try:
        for record, item_id, text in pending:
            target = AUDIO_DIR / (item_id.replace(":", "_") + ".wav")
            if not target.exists():
                audio = manager.synthesize_fish(text, profile="jarvis")
                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as handle:
                    temp = Path(handle.name)
                    handle.write(audio)
                try:
                    info = sf.info(str(temp))
                    if info.duration <= 0 or info.samplerate < 8000:
                        raise RuntimeError("invalid WAV from Fish Audio")
                    target.write_bytes(temp.read_bytes())
                finally:
                    temp.unlink(missing_ok=True)
                generated += 1
                print(f"READY {item_id}: {info.duration:.1f}s", flush=True)
            record["audio_status"] = "AUDIO_READY"
            record["audio_path"] = str(target.relative_to(ROOT)).replace("\\", "/")
    except Exception as error:
        print(f"BLOCKED: Fish Audio {type(error).__name__}: {str(error)[:160]}", flush=True)
        return_code = 2
    else:
        return_code = 0
    finally:
        # Persist progress even after a failure, so the run is resumable.
        tmp = CATALOG.with_suffix(".tmp")
        tmp.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(CATALOG)
    print(f"DONE generated={generated}", flush=True)
    return return_code


if __name__ == "__main__":
    raise SystemExit(main())
