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


def phrase_key(text: str) -> str:
    normalized = " ".join(str(text or "").split()).strip()
    return hashlib.sha1(normalized.encode("utf-8")).hexdigest()


class PhraseAudioIndex:
    def __init__(self, path: Path = INDEX_PATH) -> None:
        self.path = Path(path)
        self._lock = threading.Lock()
        self._mtime = 0.0
        self._data: dict[str, str] = {}

    def _refresh(self) -> None:
        try:
            mtime = self.path.stat().st_mtime
        except OSError:
            self._data, self._mtime = {}, 0.0
            return
        if mtime != self._mtime:
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                self._data = data.get("phrases", {}) if isinstance(data, dict) else {}
            except (OSError, ValueError):
                self._data = {}
            self._mtime = mtime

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
