"""Final transcript of a finished utterance with GigaAM v3 (Voice 2.0 stage 8).

E4: GigaAM v3 e2e-rnnt WER 0.4 % (clean and 10 dB noise) vs Vosk small
9.3 % / 16.9 %, RTF 0.05, MIT license.  Vosk stays for streaming partials,
stop words and barge-in; GigaAM rewrites only the final text of the turn.

Off unless ``JARVIS_STT_FINAL=gigaam`` (live-microphone acceptance is
required before it becomes the default).  Needs the optional package
``onnx-asr`` and its model (downloaded once from Hugging Face, cached
locally; offline afterwards).  Any failure keeps the Vosk text.
"""

from __future__ import annotations

import logging
import os
import threading
import time

logger = logging.getLogger("jarvis.voice")

MODEL_ID = os.getenv("JARVIS_GIGAAM_MODEL", "gigaam-v3-e2e-rnnt")


class FinalSTT:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._model = None
        self._warming = False
        self.last_error = ""
        self.last_ms = 0.0

    @staticmethod
    def enabled() -> bool:
        try:
            from voice_engine.runtime_settings import setting
        except ImportError:  # legacy scripts
            return str(os.getenv("JARVIS_STT_FINAL", "") or "").strip().lower() == "gigaam"
        return setting("JARVIS_STT_FINAL").lower() == "gigaam"

    @staticmethod
    def available() -> bool:
        try:
            import importlib.util

            return importlib.util.find_spec("onnx_asr") is not None
        except Exception:  # noqa: BLE001
            return False

    def _get(self):
        if self._model is None:
            import onnx_asr

            self._model = onnx_asr.load_model(MODEL_ID)
        return self._model

    def warmup_async(self) -> None:
        if not (self.enabled() and self.available()) or self._model is not None or self._warming:
            return
        self._warming = True
        threading.Thread(target=self._warm, name="jarvis-gigaam-warmup", daemon=True).start()

    def _warm(self) -> None:
        try:
            with self._lock:
                self._get()
            logger.info("voice.stt_final.ready model=%s", MODEL_ID)
        except Exception as error:  # noqa: BLE001
            self.last_error = type(error).__name__
            logger.warning("voice.stt_final.load_failed error=%s", self.last_error)
        finally:
            self._warming = False

    def transcribe(self, pcm16: bytes, sample_rate: int = 16000) -> str:
        """Text of 16-bit mono PCM, or "" (caller keeps its own text)."""
        if not pcm16 or not (self.enabled() and self.available()):
            return ""
        if self._model is None:
            # Still loading: never make the user wait a minute, use Vosk.
            self.warmup_async()
            return ""
        began = time.perf_counter()
        try:
            import re

            import numpy as np

            audio = np.frombuffer(pcm16, dtype="<i2").astype("float32") / 32768.0
            with self._lock:
                text = self._get().recognize(audio, sample_rate=sample_rate)
            self.last_error = ""
            # Same shape as Vosk text (lower case, no punctuation), so command
            # matchers like «сверни браузер» do not trip over a final period.
            text = re.sub(r"[.,!?;:«»\"()…]", " ", str(text or ""))
            return " ".join(text.split()).strip().lower()
        except Exception as error:  # noqa: BLE001 - never lose the turn
            self.last_error = type(error).__name__
            logger.warning("voice.stt_final.failed error=%s", self.last_error)
            return ""
        finally:
            self.last_ms = round((time.perf_counter() - began) * 1000, 1)


FINAL_STT = FinalSTT()
