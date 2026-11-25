"""Apply intent_rewrites_2026_11_24.REWRITES to the voice questions library.

Idempotent: old replies of a rewritten intent are kept but disabled
(``enabled: false``); new replies are added once as ready text-only replies.
A one-time safety copy of questions.json is written next to it first.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from services.local_response_service import LocalResponseService  # noqa: E402
from voice_engine.intent_additions_wave2 import ADDITIONS, CURATED_GROUPS, REPLACE  # noqa: E402
from voice_engine.intent_rewrites_2026_11_24 import REWRITES  # noqa: E402


def main() -> int:
    path = LocalResponseService(ROOT / "backend").questions_path
    path = path if path.is_absolute() else ROOT / path
    backup = path.with_name(path.name + ".pre_rewrite_20261124")
    if not backup.exists():
        shutil.copy2(path, backup)
    data = json.loads(path.read_text(encoding="utf-8"))
    changed = 0
    for intent in data["intents"]:
        replies = REWRITES.get(intent["id"])
        if not replies:
            continue
        existing = {r.get("text") for r in intent["responses"]}
        for response in intent["responses"]:
            if not str(response.get("id", "")).startswith("rewrite_"):
                response["enabled"] = False
        for index, text in enumerate(replies, 1):
            if text in existing:
                continue
            intent["responses"].append({
                "id": f"rewrite_{index:02d}",
                "response_id": f"{intent['id']}:rewrite_{index:02d}",
                "text": text,
                "status": "ready",
                "text_only": True,
                "enabled": True,
                "source": "rewrite_2026_11_24",
            })
        changed += 1
    added = 0
    for intent in data["intents"]:
        extra = None if intent["id"] in CURATED_GROUPS else ADDITIONS.get(intent["id"])
        if not extra:
            continue
        existing = {r.get("text") for r in intent["responses"]}
        if intent["id"] in REPLACE:
            for response in intent["responses"]:
                if not str(response.get("id", "")).startswith(("rewrite_", "wave2_")):
                    response["enabled"] = False
        for index, text in enumerate(extra, 1):
            if text in existing:
                continue
            intent["responses"].append({
                "id": f"wave2_{index:02d}", "response_id": f"{intent['id']}:wave2_{index:02d}",
                "text": text, "status": "ready", "text_only": True, "enabled": True,
                "source": "wave2_2026_11_24",
            })
            added += 1
    print(f"wave2 replies added: {added}")
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)
    print(f"rewritten intents: {changed}; backup: {backup}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
