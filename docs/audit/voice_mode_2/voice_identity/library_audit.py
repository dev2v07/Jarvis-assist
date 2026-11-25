"""Read-only audit of the Jarvis voice library (Voice Identity research).

Walks the known audio folders, reads WAV headers/frames (soundfile, read
only), and reports counts, durations, formats and duplicates.  Nothing is
written next to the audio; output goes to the JSON given on the command line.

Usage: python library_audit.py <repo-root> <out.json>
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]).resolve()

FOLDERS = {
    "voice_engine/sound (корень)": ROOT / "backend" / "voice_engine" / "sound",
    "data/Bible/.internal/audio": ROOT / "data" / "Bible" / ".internal" / "audio",
    "frontend/assets/onboarding_voice": ROOT / "frontend" / "assets" / "onboarding_voice",
}


def main() -> int:
    import soundfile as sf

    report = {"folders": {}, "totals": {}}
    hashes: dict[str, list[str]] = defaultdict(list)
    all_rows = []
    for label, folder in FOLDERS.items():
        if not folder.exists():
            report["folders"][label] = {"exists": False}
            continue
        rows = []
        for path in sorted(folder.rglob("*")):
            if path.suffix.lower() not in {".wav", ".mp3", ".ogg", ".flac"}:
                continue
            row = {"rel": str(path.relative_to(ROOT)), "bytes": path.stat().st_size}
            try:
                info = sf.info(str(path))
                row.update(rate=info.samplerate, channels=info.channels, seconds=round(info.duration, 2),
                           subtype=info.subtype, format=info.format)
            except Exception as error:
                row["error"] = type(error).__name__
            digest = hashlib.sha1(path.read_bytes()).hexdigest()[:16]
            hashes[digest].append(row["rel"])
            rows.append(row)
        all_rows += rows
        durations = [r.get("seconds", 0) for r in rows if "seconds" in r]
        sub = Counter(str(Path(r["rel"]).parent.relative_to(folder.relative_to(ROOT)) if False else Path(r["rel"]).parent) for r in rows)
        report["folders"][label] = {
            "exists": True,
            "files": len(rows),
            "unreadable": sum(1 for r in rows if "error" in r),
            "total_minutes": round(sum(durations) / 60, 1),
            "median_seconds": sorted(durations)[len(durations) // 2] if durations else 0,
            "longest_seconds": max(durations) if durations else 0,
            "over_10s": sum(1 for d in durations if d >= 10),
            "rates": dict(Counter(r.get("rate") for r in rows)),
            "channels": dict(Counter(r.get("channels") for r in rows)),
            "subtypes": dict(Counter(r.get("subtype") for r in rows)),
            "subfolders": dict(Counter(str(Path(r["rel"]).parent) for r in rows).most_common(25)),
        }
    duplicates = [paths for paths in hashes.values() if len(paths) > 1]
    report["totals"] = {
        "files": len(all_rows),
        "total_minutes": round(sum(r.get("seconds", 0) for r in all_rows) / 60, 1),
        "identical_file_groups": len(duplicates),
        "identical_files_extra": sum(len(g) - 1 for g in duplicates),
        "duplicate_examples": duplicates[:8],
    }
    report["longest"] = sorted(
        ({"rel": r["rel"], "seconds": r.get("seconds", 0)} for r in all_rows), key=lambda x: -x["seconds"]
    )[:15]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report["totals"], ensure_ascii=False))
    for label, data in report["folders"].items():
        print(label, json.dumps({k: data.get(k) for k in ("files", "total_minutes", "median_seconds", "longest_seconds", "over_10s", "rates", "channels")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
