"""Speed of the production offline voice (voice_engine.xtts_engine.XTTS_FISH)."""

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "backend"))
PHRASES = json.loads((Path(__file__).with_name("e3_phrases.json")).read_text(encoding="utf-8"))

from voice_engine.xtts_engine import XTTS_FISH  # noqa: E402

began = time.perf_counter()
XTTS_FISH.warmup()
print(json.dumps({"load_s": round(time.perf_counter() - began, 1), **XTTS_FISH.status()}, ensure_ascii=False), flush=True)
XTTS_FISH.synthesize("Проверка.")
rows = []
for item in PHRASES:
    began = time.perf_counter()
    audio, rate = XTTS_FISH.synthesize(item["text"])
    spent = time.perf_counter() - began
    row = {"name": item["name"], "synth_s": round(spent, 2), "audio_s": round(len(audio) / rate, 2),
           "rtf": round(spent / (len(audio) / rate), 2)}
    rows.append(row)
    print(json.dumps(row, ensure_ascii=False), flush=True)
out = Path(__file__).with_name("e3b") / "stage1_engine_speed.json"
out.write_text(json.dumps({"status": XTTS_FISH.status(), "rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
