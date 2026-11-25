"""Local XTTS v2 voice of Jarvis cloned from the Fish Audio recordings.

Voice 2.0 stage 1 (owner decision 2026-11-25): the offline Jarvis voice is
XTTS v2 conditioned on Jarvis' own Fish recordings, never on film clips.

* The speaker latents are computed once per reference and cached; the old
  path recomputed them for every sentence (2.5-3x slower).
* Thread count: the torch build's own default unless ``JARVIS_XTTS_THREADS``
  is set; NaN audio with several threads falls back to one thread.
* Inference is serialized: one XTTS model instance is shared.
* Audio containing NaN is never returned; the caller sees an error instead.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from pathlib import Path

logger = logging.getLogger("jarvis.voice")

SAMPLE_RATE = 24000
MODEL_NAME = os.getenv("JARVIS_TTS_MODEL", "tts_models/multilingual/multi-dataset/xtts_v2")
_HERE = Path(__file__).resolve().parent
DEFAULT_REFERENCE = _HERE / "voice_refs" / "jarvis_fish_reference.wav"
LIBRARY_PHRASES = _HERE.parent.parent / "data" / "Bible" / ".internal" / "audio" / "library" / "phrases"


def reference_paths() -> list[str]:
    """Fish-voice reference for cloning: explicit file, bundled file, or library phrases."""
    explicit = str(os.getenv("JARVIS_XTTS_REFERENCE", "") or "").strip()
    if explicit and Path(explicit).is_file():
        return [explicit]
    if DEFAULT_REFERENCE.is_file():
        return [str(DEFAULT_REFERENCE)]
    # Fallback: a few medium-length Fish phrases from the Voice Library
    # (read-only).  Sorted for a stable voice between runs.
    try:
        import soundfile as sf

        chosen, total = [], 0.0
        for path in sorted(LIBRARY_PHRASES.glob("*.wav")):
            info = sf.info(str(path))
            seconds = info.frames / float(info.samplerate or 1)
            if 3.0 <= seconds <= 9.0:
                chosen.append(str(path))
                total += seconds
            if total >= 24.0:
                break
        return chosen
    except Exception:  # noqa: BLE001 - reported by the caller as "no reference"
        return []


def _thread_count() -> int:
    """Threads for one XTTS synthesis: ``JARVIS_XTTS_THREADS`` or half the logical CPUs.

    The voice runtime keeps torch at one thread for VAD; XTTS raises it only
    while it synthesizes (see ``synthesize``).  A torch build that produces
    NaN audio with several threads falls back to one thread automatically.
    """
    raw = str(os.getenv("JARVIS_XTTS_THREADS", "") or "").strip()
    if raw.isdigit() and int(raw) > 0:
        return int(raw)
    return max(1, (os.cpu_count() or 2) // 2)


def _local_model_dir() -> Path | None:
    """The already downloaded XTTS checkpoint, loaded by path: no network check."""
    root = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "tts"
    folder = root / MODEL_NAME.replace("/", "--")
    return folder if (folder / "config.json").is_file() and (folder / "model.pth").is_file() else None


class XttsFishVoice:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._model = None
        self._latents = None
        self._reference: tuple[str, ...] = ()
        self.load_seconds = 0.0
        self.last_error = ""
        self._threads = 1

    @property
    def loaded(self) -> bool:
        return self._model is not None and self._latents is not None

    def _load(self):
        from TTS.api import TTS

        began = time.perf_counter()
        local = _local_model_dir()
        api = TTS(model_path=str(local), config_path=str(local / "config.json")) if local else TTS(MODEL_NAME)
        model = api.synthesizer.tts_model
        references = tuple(reference_paths())
        if not references:
            raise RuntimeError("Нет образца голоса Jarvis для XTTS")
        gpt, speaker = model.get_conditioning_latents(audio_path=list(references))
        self._model = model
        self._latents = (gpt.clone(), speaker.clone())
        self._reference = references
        self.load_seconds = round(time.perf_counter() - began, 2)
        self._threads = _thread_count()
        logger.info(
            "voice.xtts.ready seconds=%s references=%s threads=%s local=%s",
            self.load_seconds, len(references), self._threads, bool(local),
        )

    def warmup(self) -> bool:
        try:
            with self._lock:
                if not self.loaded:
                    self._load()
            return True
        except Exception as error:  # noqa: BLE001 - surfaced through status
            self.last_error = str(error)
            logger.warning("voice.xtts.warmup_failed error=%s", type(error).__name__)
            return False

    def warmup_async(self) -> None:
        if self.loaded:
            return
        threading.Thread(target=self.warmup, name="jarvis-xtts-warmup", daemon=True).start()

    def synthesize(self, text: str):
        """Return ``(audio float32 numpy, 24000)`` in the Jarvis (Fish) voice."""
        import numpy as np
        import torch

        with self._lock:
            if not self.loaded:
                self._load()
            previous_threads = torch.get_num_threads()
            try:
                return self._synthesize_locked(text, np, torch)
            finally:
                torch.set_num_threads(previous_threads)

    def _synthesize_locked(self, text, np, torch):
        for attempt in (1, 2):
            audio = None
            torch.set_num_threads(self._threads)
            try:
                gpt, speaker = self._latents
                with torch.no_grad():
                    out = self._model.inference(
                        str(text), "ru", gpt, speaker, temperature=0.7, enable_text_splitting=True,
                    )
                wav = out["wav"]
                if hasattr(wav, "detach"):
                    wav = wav.detach().cpu().numpy()
                audio = np.asarray(wav, dtype="float32")
            except RuntimeError as error:
                # Some torch builds produce NaN probabilities with several
                # OpenMP threads ("probability tensor contains inf/nan").
                if "nan" not in str(error).lower() and "inf" not in str(error).lower():
                    raise
            if audio is not None and audio.size and np.isfinite(audio).all():
                self.last_error = ""
                return audio, SAMPLE_RATE
            if attempt == 1 and self._threads > 1:
                logger.warning("voice.xtts.nan_multithread -> single thread")
                self._threads = 1  # remembered for the rest of the session
                continue
            break
        self.last_error = "XTTS вернул пустой или повреждённый звук"
        raise RuntimeError(self.last_error)

    def status(self) -> dict:
        return {
            "loaded": self.loaded,
            "load_seconds": self.load_seconds,
            "references": len(self._reference),
            "threads": self._threads,
            "last_error": self.last_error,
        }


XTTS_FISH = XttsFishVoice()
