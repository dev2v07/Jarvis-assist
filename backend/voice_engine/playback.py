"""What Jarvis is playing right now (Voice Mode 2.0, Phase C).

The echo gate needs to know how loud Jarvis's own voice is at every moment so
that it can tell his echo in the microphone from a person who started to
speak.  Players register the audio they are about to play; the monitor keeps
only a coarse loudness envelope (no audio, no text).

The monitor never plays or stops anything itself.
"""

from __future__ import annotations

import threading
import time

BLOCK_SECONDS = 0.032  # same grid as the 512-sample microphone blocks at 16 kHz


class PlaybackMonitor:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._envelope: list[float] = []   # mean power per block, full scale = 1.0
        self._started_at = 0.0
        self._ended_at = 0.0
        self._active = False
        self.seq = 0

    def begin(self, audio, sample_rate: int) -> None:
        """Register audio that starts playing now."""
        envelope: list[float] = []
        try:
            import numpy as np

            data = np.asarray(audio, dtype="float32")
            if data.ndim > 1:
                data = data.mean(axis=1)
            step = max(1, int(round(float(sample_rate) * BLOCK_SECONDS)))
            usable = (len(data) // step) * step
            if usable:
                blocks = data[:usable].reshape(-1, step)
                envelope = [float(value) for value in (blocks * blocks).mean(axis=1)]
        except Exception:
            envelope = []
        with self._lock:
            self._envelope = envelope
            self._started_at = time.monotonic()
            self._ended_at = 0.0
            self._active = True
            self.seq += 1

    def begin_stream(self, sample_rate: int) -> None:
        """Register streamed audio whose blocks arrive while it plays (Fish stream)."""
        with self._lock:
            self._envelope = []
            self._stream_rate = int(sample_rate)
            self._stream_rest = None
            self._started_at = time.monotonic()
            self._ended_at = 0.0
            self._active = True
            self.seq += 1

    def extend(self, audio) -> None:
        """Append the envelope of the next streamed chunk (float audio)."""
        try:
            import numpy as np

            data = np.asarray(audio, dtype="float32")
            with self._lock:
                rate = getattr(self, "_stream_rate", 0)
                rest = getattr(self, "_stream_rest", None)
            if not rate:
                return
            if rest is not None and len(rest):
                data = np.concatenate([rest, data])
            step = max(1, int(round(float(rate) * BLOCK_SECONDS)))
            usable = (len(data) // step) * step
            blocks = data[:usable].reshape(-1, step) if usable else data[:0].reshape(0, step)
            values = [float(value) for value in (blocks * blocks).mean(axis=1)] if usable else []
            with self._lock:
                self._envelope.extend(values)
                self._stream_rest = data[usable:]
        except Exception:
            return

    def end(self) -> None:
        """Playback finished or was stopped now."""
        with self._lock:
            if self._active:
                self._active = False
                self._ended_at = time.monotonic()

    @property
    def active(self) -> bool:
        with self._lock:
            return self._active

    def started_at(self) -> float:
        with self._lock:
            return self._started_at

    def reference_power(self, now: float | None = None, max_lag: float = 0.6) -> float:
        """Loudest block Jarvis played within the last ``max_lag`` seconds.

        Device and room delay between "sent to the sound card" and "arrives
        in the microphone" is unknown and jittery, so the gate compares the
        microphone with the loudest recent reference instead of one aligned
        sample.  Returns 0.0 when nothing was played in that window.
        """
        now = time.monotonic() if now is None else now
        with self._lock:
            if not self._envelope or not self._started_at:
                return 0.0
            stop_at = self._ended_at if (not self._active and self._ended_at) else now
            first = int((now - max_lag - self._started_at) / BLOCK_SECONDS)
            last = int((min(now, stop_at) - self._started_at) / BLOCK_SECONDS)
            first = max(0, first)
            last = min(len(self._envelope) - 1, last)
            if last < first:
                return 0.0
            return max(self._envelope[first:last + 1])

    def recently_played(self, now: float | None = None, tail: float = 0.6) -> bool:
        """True while Jarvis's voice may still be reaching the microphone."""
        now = time.monotonic() if now is None else now
        with self._lock:
            if self._active:
                return True
            return bool(self._ended_at and now - self._ended_at <= tail)


MONITOR = PlaybackMonitor()
