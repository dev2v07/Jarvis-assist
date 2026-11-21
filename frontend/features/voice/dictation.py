"""Local push-to-record dictation worker (Vosk, 16 kHz mono)."""

from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import QObject, Signal, Slot


class VoiceDictationWorker(QObject):
    """Record one bounded push-to-record utterance and transcribe it locally."""

    recognized = Signal(str)
    failed = Signal(str)
    cancelled = Signal()
    state_changed = Signal(str)
    level_changed = Signal(float)
    finished = Signal()

    def __init__(self, device_index: int, model_path: str):
        super().__init__()
        self.device_index = int(device_index)
        self.model_path = str(model_path)
        self._stop_event = threading.Event()
        self._cancel_event = threading.Event()

    def request_stop(self):
        self._stop_event.set()

    def request_cancel(self):
        self._cancel_event.set()
        self._stop_event.set()

    @Slot()
    def run(self):
        try:
            import json as _json
            import queue as _queue
            import sounddevice as sd
            from vosk import KaldiRecognizer, Model

            model_path = Path(self.model_path)
            if not model_path.is_dir():
                raise RuntimeError("Русская модель распознавания не найдена")

            audio_queue = _queue.Queue(maxsize=24)
            recognizer = KaldiRecognizer(Model(str(model_path)), 16000)
            import time as _time
            from array import array as _array
            last_level_emit = 0.0

            def callback(indata, frames, time_info, status):
                nonlocal last_level_emit
                if status:
                    # Device warnings are not fatal; the final recognizer
                    # result remains the source of truth.
                    return
                try:
                    now = _time.monotonic()
                    if now - last_level_emit >= 0.06:
                        samples = _array("h", bytes(indata))
                        peak = max((abs(sample) for sample in samples), default=0) / 32768.0
                        self.level_changed.emit(min(1.0, float(peak)))
                        last_level_emit = now
                    audio_queue.put_nowait(bytes(indata))
                except _queue.Full:
                    pass

            device = None if self.device_index < 0 else self.device_index
            self.state_changed.emit("Запись… нажмите микрофон ещё раз для остановки")
            with sd.RawInputStream(
                samplerate=16000,
                blocksize=4000,
                device=device,
                dtype="int16",
                channels=1,
                callback=callback,
            ):
                while not self._stop_event.is_set():
                    try:
                        data = audio_queue.get(timeout=0.2)
                    except _queue.Empty:
                        continue
                    recognizer.AcceptWaveform(data)

            # Process blocks already delivered by PortAudio before asking Vosk
            # for its final result; otherwise the last spoken syllables can
            # remain in the queue when Enter/stop is pressed.
            while True:
                try:
                    recognizer.AcceptWaveform(audio_queue.get_nowait())
                except _queue.Empty:
                    break

            if self._cancel_event.is_set():
                self.cancelled.emit()
                return

            self.state_changed.emit("Распознаю…")
            result = _json.loads(recognizer.FinalResult() or "{}")
            text = " ".join(str(result.get("text") or "").split()).strip()
            if text:
                self.recognized.emit(text)
            else:
                self.failed.emit("Речь не распознана")
        except Exception as error:
            self.failed.emit(self._safe_error(error))
        finally:
            self.finished.emit()

    @staticmethod
    def _safe_error(error: Exception) -> str:
        text = str(error).lower()
        if "input device" in text or "no default input" in text or "device" in text:
            return "Микрофон недоступен или не выбран"
        if "permission" in text or "access" in text:
            return "Нет доступа к микрофону"
        return "Не удалось распознать речь"
