"""Sentence-by-sentence speech for one voice turn (Voice Mode 2.0, Phase C).

``SentenceSplitter`` turns a stream of model deltas into complete sentences.
``SentenceSpeaker`` synthesizes those sentences ahead of time and plays them
strictly in order.  Every sentence is one audio job with its own timings, so
after an interruption the owner knows exactly which sentences were played to
the end - no estimate is involved.

The module knows nothing about Fish Audio, sounddevice or the chat store:
``synthesize`` and ``play`` are injected by the voice runtime.
"""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

_SENTENCE_END = re.compile(r"[.!?…]+[\"»”)\]]*(?=\s)")


class SentenceSplitter:
    """Incremental splitter; ``feed`` returns the sentences completed so far."""

    def __init__(self, first_min_chars: int = 12, min_chars: int = 28, max_chars: int = 260):
        self.first_min_chars = first_min_chars
        self.min_chars = min_chars
        self.max_chars = max_chars
        self._buffer = ""
        self._emitted = 0

    def feed(self, delta: str) -> list[str]:
        self._buffer += str(delta or "")
        return self._drain(final=False)

    def flush(self) -> list[str]:
        return self._drain(final=True)

    def _drain(self, final: bool) -> list[str]:
        sentences: list[str] = []
        while True:
            text = self._buffer
            minimum = self.first_min_chars if self._emitted == 0 else self.min_chars
            cut = None
            for match in _SENTENCE_END.finditer(text):
                if len(text[:match.end()].strip()) >= minimum:
                    cut = match.end()
                    break
            if cut is None and len(text) > self.max_chars:
                # A very long clause: break at the last comma/space so the
                # first audio is not held back by one endless sentence.
                window = text[: self.max_chars]
                soft = max(window.rfind(", "), window.rfind("; "), window.rfind(" — "))
                cut = (soft + 1) if soft > self.max_chars // 2 else window.rfind(" ")
                if cut <= 0:
                    cut = None
            if cut is None:
                break
            sentence = " ".join(text[:cut].split())
            self._buffer = text[cut:]
            if sentence:
                sentences.append(sentence)
                self._emitted += 1
        if final:
            rest = " ".join(self._buffer.split())
            self._buffer = ""
            if rest:
                sentences.append(rest)
                self._emitted += 1
        return sentences


def split_sentences(text: str, **kwargs) -> list[str]:
    splitter = SentenceSplitter(**kwargs)
    return splitter.feed(text) + splitter.flush()


@dataclass
class Segment:
    index: int
    text: str
    state: str = "queued"   # queued, synthesizing, ready, playing, played, interrupted, skipped, failed
    audio: object = None
    rate: int = 0
    duration: float = 0.0
    synth_started: float = 0.0
    synth_done: float = 0.0
    play_started: float = 0.0
    play_ended: float = 0.0
    error: str = ""
    cached: bool = False    # played from a pre-recorded file: no TTS request
    fed_at: float = 0.0

    def timings(self) -> dict:
        """Numbers only (no text): what happened to this sentence."""
        def ms(start: float, end: float):
            return round((end - start) * 1000, 1) if start and end else None

        return {
            "index": self.index, "chars": len(self.text), "state": self.state, "cached": self.cached,
            "wait_for_synth_ms": ms(self.fed_at, self.synth_started),
            "synth_ms": ms(self.synth_started, self.synth_done),
            "audio_ms": round(self.duration * 1000, 1) if self.duration else None,
            "ready_to_play_ms": ms(self.synth_done, self.play_started),
        }


@dataclass
class SpeechReport:
    segments: list[Segment] = field(default_factory=list)

    @property
    def played_text(self) -> str:
        return " ".join(s.text for s in self.segments if s.state == "played")

    @property
    def started_text(self) -> str:
        return " ".join(s.text for s in self.segments if s.state in {"played", "playing", "interrupted"})

    @property
    def all_text(self) -> str:
        return " ".join(s.text for s in self.segments)

    @property
    def requests(self) -> int:
        return sum(1 for s in self.segments if s.synth_started and not s.cached)

    @property
    def failed(self) -> bool:
        return any(s.state == "failed" for s in self.segments)

    def gaps_ms(self) -> list[float]:
        """Silence between consecutive played sentences."""
        played = [s for s in self.segments if s.play_started]
        return [
            round((b.play_started - a.play_ended) * 1000, 1)
            for a, b in zip(played, played[1:]) if a.play_ended
        ]


class SentenceSpeaker:
    """Ordered playback of sentences that are synthesized in the background."""

    def __init__(
        self,
        synthesize: Callable[[str], tuple],
        play: Callable[[object, int], None],
        *,
        is_cancelled: Callable[[], bool],
        on_event: Callable[[str, Segment], None] | None = None,
        before_first_play: Callable[[], None] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._synthesize = synthesize
        self._play = play
        self._is_cancelled = is_cancelled
        self._on_event = on_event
        self._before_first_play = before_first_play
        self._clock = clock
        self._condition = threading.Condition()
        self._segments: list[Segment] = []
        self._finished = False
        self._cancelled = False
        self._synth_thread: threading.Thread | None = None
        self._ran = False

    # -- producer side -------------------------------------------------
    def feed(self, sentence: str) -> Segment | None:
        sentence = " ".join(str(sentence or "").split())
        if not sentence:
            return None
        with self._condition:
            if self._finished or self._cancelled:
                return None
            segment = Segment(index=len(self._segments), text=sentence, fed_at=self._clock())
            self._segments.append(segment)
            if self._synth_thread is None:
                self._synth_thread = threading.Thread(
                    target=self._synth_loop, name="jarvis-tts-synth", daemon=True
                )
                self._synth_thread.start()
            self._condition.notify_all()
            return segment

    def finish(self) -> None:
        with self._condition:
            self._finished = True
            self._condition.notify_all()

    def cancel(self) -> None:
        with self._condition:
            self._cancelled = True
            self._finished = True
            self._condition.notify_all()

    @property
    def cancelled(self) -> bool:
        return self._cancelled or self._is_cancelled()

    def report(self) -> SpeechReport:
        with self._condition:
            return SpeechReport(list(self._segments))

    def has_segments(self) -> bool:
        with self._condition:
            return bool(self._segments)

    # -- background synthesis --------------------------------------------
    def _emit(self, kind: str, segment: Segment) -> None:
        if self._on_event is not None:
            try:
                self._on_event(kind, segment)
            except Exception:
                pass

    def _synth_loop(self) -> None:
        position = 0
        while True:
            with self._condition:
                while position >= len(self._segments) and not self._finished:
                    self._condition.wait(0.1)
                    if self.cancelled:
                        break
                if self.cancelled or position >= len(self._segments):
                    for segment in self._segments[position:]:
                        if segment.state == "queued":
                            segment.state = "skipped"
                    self._condition.notify_all()
                    return
                segment = self._segments[position]
                segment.state = "synthesizing"
                segment.synth_started = self._clock()
            try:
                result = self._synthesize(segment.text)
                audio, rate = result[0], result[1]
                cached = bool(result[2]) if len(result) > 2 else False
                with self._condition:
                    segment.audio, segment.rate, segment.cached = audio, int(rate), cached
                    segment.duration = (len(audio) / float(rate)) if rate else 0.0
                    segment.synth_done = self._clock()
                    segment.state = "skipped" if self.cancelled else "ready"
                    self._condition.notify_all()
            except Exception as error:
                with self._condition:
                    segment.synth_done = self._clock()
                    segment.state = "failed"
                    segment.error = f"{type(error).__name__}: {str(error)[:120]}"
                    self._condition.notify_all()
                self._emit("sentence_failed", segment)
            position += 1

    # -- playback (runs in the single TTS queue thread) ------------------
    def run(self) -> SpeechReport:
        """Play every sentence in order; returns when done or cancelled."""
        if self._ran:
            return self.report()
        self._ran = True
        position = 0
        first = True
        while True:
            with self._condition:
                while True:
                    if self.cancelled:
                        break
                    if position < len(self._segments) and self._segments[position].state in {"ready", "failed", "skipped"}:
                        break
                    if position >= len(self._segments) and self._finished:
                        break
                    self._condition.wait(0.05)
                if self.cancelled or position >= len(self._segments):
                    break
                segment = self._segments[position]
            position += 1
            if segment.state != "ready":
                continue
            if first and self._before_first_play is not None:
                try:
                    self._before_first_play()
                except Exception:
                    pass
            if self.cancelled:
                segment.state = "skipped"
                break
            first = False
            segment.state = "playing"
            segment.play_started = self._clock()
            self._emit("sentence_started", segment)
            try:
                self._play(segment.audio, segment.rate)
            except Exception as error:
                segment.state = "failed"
                segment.error = f"{type(error).__name__}: {str(error)[:120]}"
                segment.play_ended = self._clock()
                self._emit("sentence_failed", segment)
                continue
            segment.play_ended = self._clock()
            segment.audio = None  # free memory; timings stay
            if self.cancelled:
                # Stopped while this sentence was sounding: it was not heard
                # to the end, so it is not part of the spoken text.
                segment.state = "interrupted"
                self._emit("sentence_interrupted", segment)
                break
            segment.state = "played"
            self._emit("sentence_played", segment)
        with self._condition:
            for segment in self._segments:
                if segment.state in {"queued", "synthesizing", "ready"}:
                    segment.state = "skipped"
                    segment.audio = None
            self._finished = True
            self._condition.notify_all()
        return self.report()
