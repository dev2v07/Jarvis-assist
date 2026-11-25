"""Pre-generate Fish-Jarvis WAVs for every fixed phrase Voice Mode can say.

Covers: encyclopedia answers, guided steps and story parts (exact spoken
strings), recipe step texts, rewritten instant replies and common guided
phrases.  Resumable: already generated phrases are skipped; the index is saved
every few items.  DRY RUN unless --apply.

    python backend/voice_engine/generate_phrase_wavs.py
    python backend/voice_engine/generate_phrase_wavs.py --apply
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

from services.guided_session_service import GuidedSessionService  # noqa: E402
from services.phrase_audio_index import AUDIO_DIR, INDEX_PATH, phrase_key  # noqa: E402

ENCYCLOPEDIA = ROOT / "data/Bible/.internal/sources/knowledge3/encyclopedia/catalog.json"
ENTERTAINMENT = ROOT / "data/Bible/.internal/sources/knowledge3/entertainment/catalog.json"
QUESTIONS = ROOT / "data/Bible/.internal/sources/voice_responses/questions.json"

COMMON = [
    "Выполнено, сэр.",
    "Это был последний шаг, сэр. Всё готово.",
    "Хорошо, сэр, закончили. Обращайтесь, если что.",
]


def guided_texts(card: dict) -> list[str]:
    """Exact strings GuidedSessionService says while walking this card."""
    guided = GuidedSessionService()
    knowledge = {"id": card["id"], "title": card.get("title"), "answer": card.get("answer"),
                 "story": card.get("story"), "source": "encyclopedia"}
    session = guided.remember("gen", knowledge, card)
    if session is None or not session.steps:
        return []
    texts = [guided.handle("gen", "давай")]
    for _ in range(len(session.steps) - 1):
        texts.append(guided.handle("gen", "дальше"))
    return [t for t in texts if t]


def collect() -> list[str]:
    texts: list[str] = []
    enc = json.loads(ENCYCLOPEDIA.read_text(encoding="utf-8"))
    served = [i for i in enc["items"] if i.get("status") == "VERIFIED"]
    texts += [i["answer"] for i in served]
    questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    texts += [r["text"] for it in questions["intents"] for r in it["responses"]
              if r.get("text_only") and r.get("enabled", True) and r.get("status") == "ready"]
    texts += COMMON
    for item in served:
        texts += guided_texts(item)
    ent = json.loads(ENTERTAINMENT.read_text(encoding="utf-8"))
    for item in ent["items"]:
        if item.get("steps"):
            texts += guided_texts({**item, "source": "entertainment"})
    from voice_engine.phrases_wave3 import phrases as wave3_phrases

    texts += wave3_phrases()
    seen, unique = set(), []
    for text in texts:
        key = phrase_key(text)
        if text and key not in seen:
            seen.add(key)
            unique.append(text)
    return unique


def load_index() -> dict:
    try:
        return json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"version": 1, "voice_profile": "fish_jarvis", "phrases": {}}


def save_index(index: dict) -> None:
    INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = INDEX_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(INDEX_PATH)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    index = load_index()
    texts = collect()
    pending = [t for t in texts if phrase_key(t) not in index["phrases"]
               or not (ROOT / index["phrases"][phrase_key(t)]).is_file()]
    if args.limit:
        pending = pending[: args.limit]
    print(f"TOTAL {len(texts)} phrases; PENDING {len(pending)}, {sum(map(len, pending))} chars", flush=True)
    if not args.apply:
        print("DRY RUN: add --apply to generate.", flush=True)
        return 0
    import soundfile as sf
    from voice_engine.voice_models import VoiceModelManager

    manager = VoiceModelManager(ROOT / "backend")
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    done = failures = 0
    for number, text in enumerate(pending, 1):
        key = phrase_key(text)
        target = AUDIO_DIR / f"{key}.wav"
        try:
            if not target.is_file():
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
                    info = sf.info(str(temp))
                    if info.duration <= 0:
                        raise RuntimeError("empty wav")
                    target.write_bytes(temp.read_bytes())
                finally:
                    temp.unlink(missing_ok=True)
            index["phrases"][key] = str(target.relative_to(ROOT)).replace("\\", "/")
            done += 1
        except Exception as error:
            failures += 1
            print(f"FAILED {number}: {type(error).__name__}: {str(error)[:120]}", flush=True)
            if failures >= 10:
                save_index(index)
                print("BLOCKED: too many failures, stopping (resumable)", flush=True)
                return 2
        if number % 10 == 0:
            save_index(index)
            print(f"PROGRESS {number}/{len(pending)}", flush=True)
    save_index(index)
    print(f"DONE generated={done} failures={failures} indexed={len(index['phrases'])}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
