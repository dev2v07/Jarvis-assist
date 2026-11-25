"""Coqui XTTS fallback through voice_engine.tts.synthesize (Phase D).

Uses the locally cached xtts_v2 model only; nothing is downloaded and the
audio is not played (it is checked for length and sample rate only).
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]).resolve()
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("COQUI_TOS_AGREED", "")  # never answer a licence prompt for the user


def main() -> int:
    result = {"engine": "xtts_v2 (model_id=jarvis)"}
    started = time.perf_counter()
    try:
        from voice_engine import tts

        audio, rate = tts.synthesize("Проверка резервного голоса Джарвиса.", model_id="jarvis")
        result.update(ok=True, rate=int(rate), seconds=round(len(audio) / float(rate), 2))
    except Exception as error:
        result.update(ok=False, error=f"{type(error).__name__}: {str(error).splitlines()[0][:200] if str(error) else ''}")
    result["total_s"] = round(time.perf_counter() - started, 1)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
