"""Pre-generated Fish-Jarvis audio for exact phrases (Knowledge Library, Voice Mode).

``generate_phrase_wavs.py`` synthesizes library answers, guided steps, story
parts and rewritten instant replies once and records them here as
``sha1(normalized text) -> wav path``.  ``VoiceRuntime._speak_tts`` plays the
WAV instead of a live Fish request when the selected voice is Fish Jarvis and
the exact text was pre-generated — same voice, no network delay.
"""

from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
INDEX_PATH = PROJECT_ROOT / "data/Bible/.internal/audio/library/phrases/index.json"
AUDIO_DIR = INDEX_PATH.parent
# Separate index of the dialogue library (clarifying questions, follow-ups,
# slot prompts, confirmations); written by generate_dialogue_wavs.py so the
# main index is never rewritten.  Same format: {"phrases": {sha1: path}}.
DIALOGUE_INDEX_PATH = AUDIO_DIR / "index_dialogue.json"


def phrase_key(text: str) -> str:
    normalized = " ".join(str(text or "").split()).strip()
    return hashlib.sha1(normalized.encode("utf-8")).hexdigest()


class PhraseAudioIndex:
    def __init__(self, path: Path = INDEX_PATH, extra_paths: tuple[Path, ...] | None = None) -> None:
        self.path = Path(path)
        if extra_paths is None:
            extra_paths = (DIALOGUE_INDEX_PATH,) if self.path == INDEX_PATH else ()
        self.paths = (self.path, *(Path(item) for item in extra_paths))
        self._lock = threading.Lock()
        self._mtimes: tuple[float, ...] = ()
        self._data: dict[str, str] = {}

    @staticmethod
    def _read(path: Path) -> dict[str, str]:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        phrases = data.get("phrases", {}) if isinstance(data, dict) else {}
        return phrases if isinstance(phrases, dict) else {}

    def _refresh(self) -> None:
        mtimes = []
        for path in self.paths:
            try:
                mtimes.append(path.stat().st_mtime)
            except OSError:
                mtimes.append(0.0)
        mtimes = tuple(mtimes)
        if mtimes == self._mtimes:
            return
        merged: dict[str, str] = {}
        # Later indexes only add phrases; the main index wins on a conflict.
        for path, mtime in reversed(list(zip(self.paths, mtimes))):
            if mtime:
                merged.update(self._read(path))
        self._data = merged
        self._mtimes = mtimes

    def lookup(self, text: str) -> Path | None:
        with self._lock:
            self._refresh()
            relative = self._data.get(phrase_key(text))
        if not relative:
            return None
        path = Path(relative)
        path = path if path.is_absolute() else PROJECT_ROOT / path
        return path if path.is_file() else None

    def __len__(self) -> int:
        with self._lock:
            self._refresh()
            return len(self._data)


PHRASE_AUDIO = PhraseAudioIndex()
