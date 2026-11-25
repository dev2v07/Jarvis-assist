"""One-speaker-at-a-time TTS queue for streamed assistant replies."""

from __future__ import annotations

import queue
import threading
from collections.abc import Callable
from dataclasses import dataclass, field


@dataclass
class SpeechJob:
    """One turn-bound utterance (Voice Mode 2.0).

    ``guard`` is checked right before synthesis: a job whose turn was
    cancelled or superseded is never spoken.  ``on_done`` is called exactly
    once with ``"spoken"``, ``"skipped"`` (guard refused / dropped from the
    queue) or ``"failed"`` so the owner can settle the turn.
    """

    text: str
    turn_id: str = ""
    guard: Callable[[], bool] | None = None
    on_done: Callable[[str, Exception | None], None] | None = None
    # Optional: the job plays itself (sentence-by-sentence speech).  It is
    # called in the queue thread instead of the queue's ``speak`` function.
    run: Callable[[], None] | None = None
    _settled: bool = field(default=False, repr=False)

    def settle(self, outcome: str, error: Exception | None = None) -> None:
        if self._settled:
            return
        self._settled = True
        if self.on_done is not None:
            try:
                self.on_done(outcome, error)
            except Exception:  # never kill the TTS worker from a callback
                pass


class TTSQueue:
    def __init__(self, speak: Callable[[str], None], on_error: Callable[[Exception], None] | None = None):
        self._speak = speak
        self._on_error = on_error
        self._items: queue.Queue = queue.Queue()
        self._stop = threading.Event()
        self._worker = threading.Thread(target=self._run, name="jarvis-tts-queue", daemon=True)
        self._worker.start()

    def put(self, text: str) -> None:
        text = " ".join(str(text).split()).strip()
        if text and not self._stop.is_set():
            self._items.put(text)

    def put_job(self, job: SpeechJob) -> None:
        job.text = " ".join(str(job.text).split()).strip()
        if (not job.text and job.run is None) or self._stop.is_set():
            job.settle("skipped")
            return
        self._items.put(job)

    def put_latest(self, text: str) -> None:
        """Keep the currently playing item, but discard stale pending speech."""
        self.clear()
        self.put(text)

    def put_latest_job(self, job: SpeechJob) -> None:
        self.clear()
        self.put_job(job)

    def clear(self) -> None:
        """Drop pending speech (used when the user interrupts Jarvis).

        Control items (``wait_idle`` sentinels) are preserved so a waiter is
        not left hanging; dropped turn-bound jobs are settled as skipped.
        """
        kept = []
        while True:
            try:
                item = self._items.get_nowait()
                self._items.task_done()
            except queue.Empty:
                break
            if isinstance(item, tuple):
                kept.append(item)
            elif isinstance(item, SpeechJob):
                item.settle("skipped")
        for item in kept:
            self._items.put(item)

    def wait_idle(self, timeout: float = 60.0) -> bool:
        finished = threading.Event()
        self._items.put(None)
        # Sentinel is consumed only after all prior speech jobs.
        def wait_for_sentinel():
            finished.set()
        self._items.put((finished, wait_for_sentinel))  # type: ignore[arg-type]
        return finished.wait(timeout)

    def close(self) -> None:
        self._stop.set()
        self._items.put(None)
        if self._worker.is_alive() and threading.current_thread() is not self._worker:
            self._worker.join(timeout=2)
        # Anything still queued will never be spoken; let owners settle it.
        while True:
            try:
                item = self._items.get_nowait()
            except queue.Empty:
                break
            if isinstance(item, SpeechJob):
                item.settle("skipped")
            elif isinstance(item, tuple):
                item[0].set()

    def _run(self) -> None:
        while not self._stop.is_set():
            item = self._items.get()
            if item is None:
                self._items.task_done()
                continue
            if isinstance(item, tuple):
                event, callback = item
                callback()
                event.set()
                self._items.task_done()
                continue
            if isinstance(item, SpeechJob):
                try:
                    if item.guard is not None and not item.guard():
                        item.settle("skipped")
                        continue
                    if item.run is not None:
                        item.run()
                    else:
                        self._speak(item.text)
                    item.settle("spoken")
                except Exception as error:
                    if self._on_error is not None:
                        self._on_error(error)
                    item.settle("failed", error)
                finally:
                    self._items.task_done()
                continue
            try:
                self._speak(item)
            except Exception as error:
                if self._on_error is not None:
                    self._on_error(error)
            finally:
                self._items.task_done()
