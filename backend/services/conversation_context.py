"""One conversation memory for every model (Voice 2.0 stage 2).

History stays in ChatStore (SQLite, unchanged schema); voice and text chat
already read the latest messages from it.  This service adds what a short
window loses, in a model-independent form:

* user facts ("меня зовут Данил", "я пишу музыку в Cubase", "мой проект
  Jarvis Browser") extracted locally from user turns, no LLM;
* a rolling summary of the older part of each chat, written in the
  background by the local model, so the voice turn never waits for it;
* ``prompt_block(chat_id)`` - one text block any provider gets in its system
  prompt, so switching NVIDIA -> Qwen -> Gemma keeps the topic and facts.

Storage: ``<DATA_DIR>/conversation_context.json`` (no DB schema change).
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from pathlib import Path

logger = logging.getLogger("jarvis.context")

MAX_FACTS = 40
RECENT_WINDOW = 16          # messages the turn sends verbatim (voice/text)
SUMMARY_TRIGGER = 12        # unsummarized older messages before a new summary
SUMMARY_MAX_CHARS = 1200

# (key, pattern): the key lets a newer statement replace an older one
# ("меня зовут" twice keeps the last name).
FACT_PATTERNS: tuple[tuple[str, re.Pattern], ...] = tuple(
    (key, re.compile(pattern, re.IGNORECASE))
    for key, pattern in (
        ("name", r"\bменя зовут\s+([А-ЯЁA-Z][\w-]{1,30})"),
        ("city", r"\bя живу (?:в|во)\s+([\w\s-]{2,40}?)(?:[,.!?]|$)"),
        ("age", r"\bмне\s+(\d{1,2})\s+(?:год|года|лет)\b"),
        ("work", r"\bя работаю\s+([\w\s«»\"-]{2,60}?)(?:[,.!?]|$)"),
        ("music", r"\bя (?:пишу|делаю|свожу) музыку(?:\s+в\s+([\w\s-]{2,40}?))?(?:[,.!?]|$)"),
        ("project", r"\bя (?:разрабатываю|делаю|пишу|создаю)\s+([\w\s«»\"-]{2,60}?)(?:[,.!?]|$)"),
        ("project", r"\bмой проект\s+(?:называется\s+)?([\w\s«»\"-]{2,60}?)(?:[,.!?]|$)"),
        ("likes", r"\bя люблю\s+([\w\s-]{2,60}?)(?:[,.!?]|$)"),
        ("nick", r"\bмой ник\s+([\w_-]{2,30})"),
    )
)


def _data_path() -> Path:
    try:
        from config import DATA_DIR

        return Path(DATA_DIR) / "conversation_context.json"
    except Exception:  # noqa: BLE001 - tests and legacy scripts
        return Path(__file__).resolve().parents[1] / "data" / "conversation_context.json"


class ConversationContext:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else _data_path()
        self._lock = threading.RLock()
        self._busy: set[str] = set()
        self._retry_after: dict[str, float] = {}
        self._data: dict | None = None

    # -- storage -------------------------------------------------------------
    def _load(self) -> dict:
        if self._data is None:
            try:
                self._data = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                self._data = {}
            self._data.setdefault("version", 1)
            self._data.setdefault("facts", {})
            self._data.setdefault("chats", {})
        return self._data

    def _save(self) -> None:
        data = self._load()
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self.path)
        except OSError as error:
            logger.warning("context.save_failed error=%s", type(error).__name__)

    # -- facts ----------------------------------------------------------------
    @staticmethod
    def extract_facts(text: str) -> dict[str, str]:
        found: dict[str, str] = {}
        source = " ".join(str(text or "").split())
        for key, pattern in FACT_PATTERNS:
            match = pattern.search(source)
            if not match:
                continue
            sentence = match.group(0).strip(" ,.!?")
            if key in found and key != "project":
                continue
            found[key] = sentence[:160]
        return found

    def observe_user(self, text: str) -> dict[str, str]:
        """Remember facts the user states about themself.  Cheap, local."""
        found = self.extract_facts(text)
        if not found:
            return {}
        with self._lock:
            facts = self._load()["facts"]
            for key, sentence in found.items():
                facts[key] = {"text": sentence, "at": round(time.time())}
            if len(facts) > MAX_FACTS:
                for key in sorted(facts, key=lambda k: facts[k]["at"])[: len(facts) - MAX_FACTS]:
                    facts.pop(key, None)
            self._save()
        return found

    def facts(self) -> list[str]:
        with self._lock:
            items = self._load()["facts"].values()
            return [item["text"] for item in sorted(items, key=lambda item: item["at"])]

    def forget_facts(self) -> None:
        with self._lock:
            self._load()["facts"] = {}
            self._save()

    # -- summary --------------------------------------------------------------
    def summary(self, chat_id: str) -> str:
        with self._lock:
            return str(self._load()["chats"].get(str(chat_id or "default"), {}).get("summary") or "")

    def prompt_block(self, chat_id: str) -> str:
        """Context any model gets in its system prompt (facts + older topic)."""
        parts = []
        facts = self.facts()
        if facts:
            parts.append("Что известно о пользователе (он сам говорил): " + "; ".join(facts) + ".")
        summary = self.summary(chat_id)
        if summary:
            parts.append("Краткое содержание более ранней части этого разговора: " + summary)
        return " ".join(parts)

    def schedule_summary(self, chat_id: str, chat_store, summarize=None) -> bool:
        """Summarize older messages in the background when enough piled up."""
        chat_id = str(chat_id or "")
        if not chat_id or chat_store is None:
            return False
        try:
            # Cheap SQLite check first: a short chat never starts a thread.
            needed = RECENT_WINDOW + SUMMARY_TRIGGER
            if len(chat_store.list_messages(chat_id, limit=needed, latest=True)) < needed:
                return False
        except Exception:  # noqa: BLE001 - memory must never break a turn
            return False
        with self._lock:
            if chat_id in self._busy or self._retry_after.get(chat_id, 0.0) > time.monotonic():
                return False
            self._busy.add(chat_id)
        thread = threading.Thread(
            target=self._summarize_safely, args=(chat_id, chat_store, summarize),
            name="jarvis-context-summary", daemon=True,
        )
        thread.start()
        return True

    def _summarize_safely(self, chat_id: str, chat_store, summarize) -> None:
        try:
            self.summarize_now(chat_id, chat_store, summarize)
        except Exception as error:  # noqa: BLE001 - background work never breaks a turn
            logger.warning("context.summary_failed error=%s", type(error).__name__)
            with self._lock:  # model offline/busy: do not retry on every turn
                self._retry_after[chat_id] = time.monotonic() + 600.0
        finally:
            with self._lock:
                self._busy.discard(chat_id)

    def summarize_now(self, chat_id: str, chat_store, summarize=None) -> bool:
        messages = [
            item for item in chat_store.list_messages(chat_id, limit=200, latest=True)
            if item.get("content") and item.get("role") in {"user", "assistant"}
        ]
        older = messages[:-RECENT_WINDOW]
        with self._lock:
            state = dict(self._load()["chats"].get(chat_id, {}))
        until = state.get("until", "")
        if until:
            ids = [item.get("id") for item in older]
            older = older[ids.index(until) + 1:] if until in ids else older
        if len(older) < SUMMARY_TRIGGER:
            return False
        transcript = "\n".join(
            f"{'Пользователь' if item['role'] == 'user' else 'Jarvis'}: {str(item['content'])[:400]}"
            for item in older
        )
        previous = state.get("summary", "")
        summarize = summarize or _local_summarize
        text = summarize(previous, transcript)
        text = " ".join(str(text or "").split())[:SUMMARY_MAX_CHARS]
        if not text:
            return False
        with self._lock:
            self._load()["chats"][chat_id] = {
                "summary": text, "until": older[-1].get("id", ""), "at": round(time.time()),
            }
            self._save()
        logger.info("context.summary_updated chat=%s messages=%s", chat_id[:8], len(older))
        return True


def _local_summarize(previous: str, transcript: str) -> str:
    """Summary by the local model (works offline; no cloud call)."""
    import asyncio

    from services.llm_service import LocalLLMService

    prompt = (
        "Сожми разговор в краткое резюме на русском, 3-6 предложений: о чём шла речь, какие "
        "решения и договорённости, что осталось незаконченным, важные факты о пользователе. "
        "Без вступлений и списков.\n"
        + (f"Предыдущее резюме: {previous}\n" if previous else "")
        + "Новая часть разговора:\n" + transcript
    )
    llm = LocalLLMService(overrides={"HEL_LLM_PROVIDER": "ollama", "HEL_LLM_MAX_RETRIES": "0"})
    return asyncio.run(llm.chat([{"role": "user", "content": prompt}]))


CONTEXT = ConversationContext()
