"""Personal library: Synodal Bible read aloud by Fish-Jarvis, one audio file per chapter.

Personal content only (not shipped in Lite/PRO; the installer excludes data/).
Never touches the phrase library, its indexes or the Fish profile.

Input : data/Bible/.internal/sources/personal/scripture/synodal.json  (jarvis.scripture/1)
Output: data/Bible/.internal/audio/personal/bible/<NN_code>/<code>_<CCC>.ogg
        data/Bible/.internal/audio/personal/bible/<NN_code>/<code>_<CCC>.json  (verse timings)
        data/Bible/.internal/audio/personal/bible/index.json                   (manifest)

Resumable: a chapter whose .ogg and .json exist is skipped. DRY RUN unless --apply.

    python backend/voice_engine/generate_bible_audio.py                       # plan only
    python backend/voice_engine/generate_bible_audio.py --book jhn --chapters 1 --apply
    python backend/voice_engine/generate_bible_audio.py --apply --workers 3   # everything
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("JARVIS_FISH_TTS_TIMEOUT", "90")  # chapter segments are longer than chat replies

SCRIPTURE = ROOT / "data/Bible/.internal/sources/personal/scripture/synodal.json"
OUT_DIR = ROOT / "data/Bible/.internal/audio/personal/bible"
MANIFEST = OUT_DIR / "index.json"
SEGMENT_CHARS = 450      # one Fish request; keeps each call well under the timeout
PAUSE_VERSE_GROUP = 0.35  # seconds of silence between segments
PAUSE_AFTER_TITLE = 0.8

ORDINAL = ["", "первая", "вторая", "третья", "четвёртая", "пятая", "шестая", "седьмая", "восьмая", "девятая", "десятая"]


def chapter_title(book: dict, chapter: int, total: int, title: str = "") -> str:
    if title:  # personal books: «Часть первая. Глава первая.»
        head = f"{book['name']}. " if chapter == 1 else ""
        return f"{head}{title}".strip()
    if book["code"] == "psa":
        return f"Псалом {chapter}."
    head = f"{book['name']}." if chapter == 1 else ""
    return (f"{head} Глава {chapter}." if total > 1 else head).strip()


def speakable(text: str) -> str:
    """Text for TTS: drop Synodal [insert] brackets (S2 reads [..] as emotion tags) and parentheses."""
    text = re.sub(r"\s*\[\d+\]", "", text)  # LXX number variants like "сто тридцать [230]": keep the Hebrew-text number only
    text = text.replace("[", "").replace("]", "")
    text = re.sub(r"\s*\(([^)]*)\)\s*", r" — \1 — ", text)
    text = text.replace(" - ", " — ")
    return re.sub(r"\s+", " ", text).strip()


def segments_for(chapter: dict) -> list[dict]:
    segs, cur, size = [], [], 0
    for verse in chapter["verses"]:
        spoken = speakable(verse["text"])
        if cur and size + len(spoken) > SEGMENT_CHARS:
            segs.append(cur)
            cur, size = [], 0
        cur.append({"v": verse["v"], "spoken": spoken})
        size += len(spoken) + 1
    if cur:
        segs.append(cur)
    return [{"verses": s, "text": " ".join(x["spoken"] for x in s)} for s in segs]


def load_manifest() -> dict:
    try:
        return json.loads(MANIFEST.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"schema": "jarvis.scripture_audio/1", "personal": True, "voice_profile": "fish_jarvis",
                "translation": "Синодальный перевод (1876)", "format": "ogg/vorbis", "chapters": {}}


def atomic_write(path: Path, data: str) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(data, encoding="utf-8")
    tmp.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--book", default=None, help="book code, e.g. jhn, psa, gen")
    parser.add_argument("--chapters", default=None, help="e.g. 1 or 1-5")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--limit", type=int, default=0, help="max chapters this run")
    parser.add_argument("--source", default=None, help="other jarvis.scripture/1 file (personal books)")
    parser.add_argument("--out", default=None, help="audio folder for --source")
    args = parser.parse_args()
    global SCRIPTURE, OUT_DIR, MANIFEST
    if args.source:
        SCRIPTURE = (ROOT / args.source).resolve()
        OUT_DIR = (ROOT / (args.out or "data/Bible/.internal/audio/personal/books")).resolve()
        MANIFEST = OUT_DIR / "index.json"
    workers = max(1, min(4, args.workers))  # shared Fish account: never above 4 parallel requests

    doc = json.loads(SCRIPTURE.read_text(encoding="utf-8"))
    lo = hi = None
    if args.chapters:
        part = args.chapters.split("-")
        lo, hi = int(part[0]), int(part[-1])

    jobs = []
    for book in doc["books"]:
        if args.book and book["code"] != args.book:
            continue
        total = len(book["chapters"])
        for chapter in book["chapters"]:
            if lo is not None and not (lo <= chapter["c"] <= hi):
                continue
            folder = OUT_DIR / f"{book['order']:02d}_{book['code']}"
            stem = f"{book['code']}_{chapter['c']:03d}"
            if (folder / f"{stem}.ogg").is_file() and (folder / f"{stem}.json").is_file():
                continue
            jobs.append((book, chapter, total, folder, stem))
    if args.limit:
        jobs = jobs[: args.limit]

    chars = sum(len(speakable(v["text"])) for _, c, *_ in jobs for v in c["verses"])
    print(f"PENDING chapters={len(jobs)} chars={chars} workers={workers}", flush=True)
    if not args.apply:
        print("DRY RUN: add --apply to generate.", flush=True)
        return 0

    import numpy as np
    import soundfile as sf
    from voice_engine.voice_models import VoiceModelManager

    manager = VoiceModelManager(ROOT / "backend")
    manifest = load_manifest()
    lock = threading.Lock()

    def synth(text: str) -> tuple[np.ndarray, int]:
        delay = 5
        for attempt in range(8):
            try:
                raw = manager.synthesize_fish(text, profile="jarvis")
                data, rate = sf.read(io.BytesIO(raw), dtype="float32")
                if data.ndim > 1:
                    data = data.mean(axis=1)
                return data, rate
            except Exception as error:  # 429 / timeout / network: back off and retry
                if attempt == 7:
                    raise
                print(f"RETRY {attempt + 1} in {delay}s: {str(error)[:160]}", flush=True)
                time.sleep(delay)
                delay = min(delay * 2, 300)
        raise RuntimeError("unreachable")

    started = time.time()
    done_chars = 0
    failures = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for number, (book, chapter, total, folder, stem) in enumerate(jobs, 1):
            try:
                title = chapter_title(book, chapter["c"], total, chapter.get("title", ""))
                segs = segments_for(chapter)
                texts = ([title] if title else []) + [s["text"] for s in segs]
                results = list(pool.map(synth, texts))
                rate = results[0][1]
                if any(r != rate for _, r in results):
                    raise RuntimeError("mixed sample rates from Fish")
                parts, timings, pos = [], [], 0.0
                audio_iter = iter(results)
                if title:
                    data, _ = next(audio_iter)
                    parts += [data, np.zeros(int(rate * PAUSE_AFTER_TITLE), dtype="float32")]
                    pos += len(data) / rate + PAUSE_AFTER_TITLE
                for seg, (data, _) in zip(segs, audio_iter):
                    seg_len = len(data) / rate
                    weights = [max(1, len(x["spoken"])) for x in seg["verses"]]
                    acc = 0
                    for verse, w in zip(seg["verses"], weights):  # verse start estimated by text share
                        start = pos + seg_len * acc / sum(weights)
                        acc += w
                        timings.append({"v": verse["v"], "start": round(start, 2),
                                        "end": round(pos + seg_len * acc / sum(weights), 2)})
                    parts += [data, np.zeros(int(rate * PAUSE_VERSE_GROUP), dtype="float32")]
                    pos += seg_len + PAUSE_VERSE_GROUP
                audio = np.concatenate(parts)
                folder.mkdir(parents=True, exist_ok=True)
                tmp = folder / f"{stem}.tmp.ogg"
                # libsndfile 1.0.x in jarvis_env overflows the stack on one long OGG write: write ~1 s blocks
                with sf.SoundFile(str(tmp), "w", samplerate=rate, channels=1, format="OGG", subtype="VORBIS") as out:
                    for i in range(0, len(audio), rate):
                        out.write(audio[i:i + rate])
                tmp.replace(folder / f"{stem}.ogg")
                meta = {"book": book["code"], "name": book["name"], "chapter": chapter["c"], "title": title,
                        "duration": round(len(audio) / rate, 2), "sample_rate": rate,
                        "timing": "estimated within each Fish segment", "verses": timings}
                atomic_write(folder / f"{stem}.json", json.dumps(meta, ensure_ascii=False, indent=1))
                with lock:
                    manifest["chapters"][f"{book['code']}.{chapter['c']}"] = {
                        "file": f"{folder.name}/{stem}.ogg", "duration": meta["duration"]}
                    manifest["updated"] = time.strftime("%Y-%m-%dT%H:%M:%S")
                    atomic_write(MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=1))
                done_chars += sum(len(s["text"]) for s in segs)
            except Exception as error:
                failures += 1
                print(f"FAIL {stem}: {str(error)[:200]}", flush=True)
            elapsed = max(1.0, time.time() - started)
            speed = done_chars / elapsed * 3600
            left = (chars - done_chars) / speed if speed else 0
            print(f"PROGRESS {number}/{len(jobs)} {stem} speed={speed:,.0f} chars/h eta={left:.1f}h failures={failures}",
                  flush=True)
    print(f"DONE chapters={len(jobs) - failures} failures={failures}", flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
