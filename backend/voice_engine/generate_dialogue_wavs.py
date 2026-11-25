"""Wave 4: pre-generate Fish-Jarvis WAVs for dialogue nodes (data/Bible/.internal/sources/dialogue/*.json).

Separate from generate_phrase_wavs.py on purpose:
* existing phrases/index.json and existing WAVs are never written or replaced;
* new WAVs go to the same phrases/ folder by sha1(normalized text), only if the file does not exist yet;
* a text already present in index.json is reused (no Fish request);
* our own index: phrases/index_dialogue.json (same format: {"phrases": {key: path}}).

Resumable, DRY RUN unless --apply.

    python backend/voice_engine/generate_dialogue_wavs.py                 # dry run, all packs
    python backend/voice_engine/generate_dialogue_wavs.py --pack A --limit 3 --apply
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from services.phrase_audio_index import AUDIO_DIR, INDEX_PATH, phrase_key  # noqa: E402

DIALOGUE_DIR = ROOT / "data/Bible/.internal/sources/dialogue"
DIALOGUE_INDEX = AUDIO_DIR / "index_dialogue.json"


def load(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"version": 1, "voice_profile": "fish_jarvis", "phrases": {}}


def save_dialogue_index(index: dict) -> None:
    """Merge-on-save: several runs (e.g. --pack B and --pack BIBLE) may write this
    index at the same time. Re-read the file under a lock and keep entries that
    other runs added, so no run erases another run's phrases."""
    import os
    import time
    lock = DIALOGUE_INDEX.with_suffix(".lock")
    deadline = time.time() + 30
    fd = None
    while fd is None:
        try:
            fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            if time.time() > deadline:  # stale lock from a killed run
                try:
                    lock.unlink()
                except OSError:
                    pass
                deadline = time.time() + 30
            time.sleep(0.2)
    try:
        on_disk = load(DIALOGUE_INDEX).get("phrases", {})
        merged = dict(on_disk)
        merged.update(index.get("phrases", {}))
        index["phrases"] = merged
        tmp = DIALOGUE_INDEX.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(DIALOGUE_INDEX)
    finally:
        os.close(fd)
        try:
            lock.unlink()
        except OSError:
            pass


def collect(pack: str | None) -> list[str]:
    texts, seen = [], set()
    for path in sorted(DIALOGUE_DIR.glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        if pack and str(doc.get("pack", "")).upper() != pack.upper():
            continue
        for node in doc.get("nodes", []):
            if node.get("audio_status") == "RUNTIME_TTS":
                continue  # template with {placeholders}: spoken by runtime TTS
            text = node.get("text", "")
            key = phrase_key(text)
            if text and key not in seen:
                seen.add(key)
                texts.append(text)
    return texts


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--pack", default=None)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    legacy = load(INDEX_PATH).get("phrases", {})  # read-only
    index = load(DIALOGUE_INDEX)
    texts = collect(args.pack)

    reused = 0
    for text in texts:  # reuse recordings that already exist (no Fish call)
        key = phrase_key(text)
        if key not in index["phrases"] and key in legacy and (ROOT / legacy[key]).is_file():
            index["phrases"][key] = legacy[key]
            reused += 1

    pending = [t for t in texts if phrase_key(t) not in index["phrases"]
               or not (ROOT / index["phrases"][phrase_key(t)]).is_file()]
    if args.limit:
        pending = pending[: args.limit]
    print(f"TOTAL {len(texts)}; REUSED {reused}; PENDING {len(pending)}, {sum(map(len, pending))} chars", flush=True)
    if not args.apply:
        print("DRY RUN: add --apply to generate.", flush=True)
        return 0
    save_dialogue_index(index)

    import soundfile as sf
    from voice_engine.voice_models import VoiceModelManager

    manager = VoiceModelManager(ROOT / "backend")
    done = failures = 0
    for number, text in enumerate(pending, 1):
        key = phrase_key(text)
        target = AUDIO_DIR / f"{key}.wav"
        try:
            if not target.is_file():  # never overwrite an existing WAV
                audio = None
                for attempt in range(3):
                    try:
                        audio = manager.synthesize_fish(text, profile="jarvis")
                        break
                    except Exception:
                        if attempt == 2:
                            raise
                        time.sleep(3 * (attempt + 1))
                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as handle:
                    temp = Path(handle.name)
                    handle.write(audio)
                try:
                    data, rate = sf.read(str(temp))  # fixes Fish "streaming" RIFF header
                    if len(data) == 0:
                        raise RuntimeError("empty wav")
                    sf.write(str(target), data, rate, subtype="PCM_16")
                finally:
                    temp.unlink(missing_ok=True)
            index["phrases"][key] = str(target.relative_to(ROOT)).replace("\\", "/")
            done += 1
        except Exception as error:
            failures += 1
            print(f"FAILED {number}: {type(error).__name__}: {str(error)[:120]}", flush=True)
            if failures >= 10:
                save_dialogue_index(index)
                print("BLOCKED: too many failures, stopping (resumable)", flush=True)
                return 2
        if number % 10 == 0:
            save_dialogue_index(index)
            print(f"PROGRESS {number}/{len(pending)}", flush=True)
    save_dialogue_index(index)
    print(f"DONE generated={done} failures={failures} indexed={len(index['phrases'])}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
