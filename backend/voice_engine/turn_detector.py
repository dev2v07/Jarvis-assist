"""End-of-turn detection and echo gate (Voice Mode 2.0, Phase C).

Pure logic, no audio devices and no models: the caller feeds one 32 ms block
at a time together with the VAD decision.  That keeps both classes testable
on recorded files and lets the same code serve the Vosk and Whisper loops.

``UtteranceSegmenter`` decides where a user utterance starts and ends:
  * a short click is not speech (needs consecutive voiced blocks);
  * a pause inside a sentence does not end the turn;
  * a pause after an obviously unfinished phrase is given more time;
  * too little voiced audio is discarded as noise;
  * a pre-roll keeps the first sounds of the phrase.

``EchoGate`` decides, while Jarvis is speaking, whether the microphone hears
only his echo or also a person.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field

BLOCK_MS = 32.0

# Words after which a Russian phrase is clearly not finished: conjunctions,
# prepositions, fillers and verbs that still need their object.
CONTINUATION_WORDS = frozenset(
    """
    и а но или либо что чтобы как если когда пока потому поэтому который которая которое
    которые где куда откуда зачем почему в во на с со к ко по для про о об от до из за над
    под при без через между это то есть например ну э ээ эм мм значит типа короче
    спросить узнать сказать уточнить понять найти сделать хочу хотел хотела нужно надо
    могу можешь можно давай скажи расскажи объясни покажи открой включи запусти найди
    сколько какой какая какое какие чем кто
    """.split()
)


@dataclass
class EndOfTurnConfig:
    pre_roll_ms: float = 320.0        # audio kept before the first voiced block
    start_blocks: int = 2             # consecutive voiced blocks that open an utterance
    min_voiced_ms: float = 190.0      # less voiced audio than this is noise
    end_silence_ms: float = 640.0     # silence that ends a finished phrase
    hesitation_silence_ms: float = 1400.0   # silence allowed after an unfinished phrase
    max_utterance_ms: float = 30000.0

    @classmethod
    def from_env(cls, getenv) -> "EndOfTurnConfig":
        config = cls()
        for name, key in (
            ("end_silence_ms", "JARVIS_VOICE_END_SILENCE_MS"),
            ("hesitation_silence_ms", "JARVIS_VOICE_HESITATION_SILENCE_MS"),
            ("min_voiced_ms", "JARVIS_VOICE_MIN_VOICED_MS"),
        ):
            raw = str(getenv(key, "") or "").strip()
            if raw:
                try:
                    setattr(config, name, max(60.0, min(5000.0, float(raw))))
                except ValueError:
                    pass
        return config


@dataclass
class Utterance:
    audio: bytes
    voiced_ms: float
    timing: dict = field(default_factory=dict)
    reason: str = "silence"


def phrase_looks_unfinished(text: str) -> bool:
    words = str(text or "").lower().replace("ё", "е").split()
    return bool(words) and words[-1].strip(".,!?;:") in CONTINUATION_WORDS


class UtteranceSegmenter:
    def __init__(self, config: EndOfTurnConfig | None = None):
        self.config = config or EndOfTurnConfig()
        # pre-roll before the first voiced block + the voiced blocks that
        # confirm the start (they pass through the same buffer).
        self._pre_roll: deque[bytes] = deque(
            maxlen=max(1, int(self.config.pre_roll_ms / BLOCK_MS)) + self.config.start_blocks
        )
        self._speech: list[bytes] = []
        self._in_speech = False
        self._voiced_run = 0
        self._voiced_blocks = 0
        self._silence_blocks = 0
        self._timing: dict = {}

    @property
    def in_speech(self) -> bool:
        return self._in_speech

    def reset(self) -> None:
        self._pre_roll.clear()
        self._speech.clear()
        self._in_speech = False
        self._voiced_run = 0
        self._voiced_blocks = 0
        self._silence_blocks = 0
        self._timing = {}

    def seed(self, blocks: list[bytes], now: float) -> None:
        """Open an utterance from audio captured before the decision (barge-in)."""
        self.reset()
        self._speech = list(blocks)
        self._in_speech = True
        self._voiced_blocks = len(blocks)
        self._timing = {"speech_started": now, "speech_ended": now}

    def buffered(self) -> list[bytes]:
        """Audio of the utterance collected so far (including the pre-roll)."""
        return list(self._speech)

    def required_silence_ms(self, partial_text: str = "") -> float:
        if phrase_looks_unfinished(partial_text):
            return self.config.hesitation_silence_ms
        return self.config.end_silence_ms

    def feed(self, block: bytes, is_speech: bool, now: float, partial_text: str = ""):
        """Returns ``None``, ``("started", None)``, ``("utterance", Utterance)``
        or ``("discarded", reason)``."""
        if not self._in_speech:
            self._pre_roll.append(block)
            self._voiced_run = self._voiced_run + 1 if is_speech else 0
            if self._voiced_run >= self.config.start_blocks:
                self._speech = list(self._pre_roll)
                self._pre_roll.clear()
                self._in_speech = True
                self._voiced_blocks = self._voiced_run
                self._silence_blocks = 0
                self._voiced_run = 0
                self._timing = {"speech_started": now, "speech_ended": now}
                return ("started", None)
            return None
        self._speech.append(block)
        if is_speech:
            self._voiced_blocks += 1
            self._silence_blocks = 0
            self._timing["speech_ended"] = now
        else:
            self._silence_blocks += 1
        silence_ms = self._silence_blocks * BLOCK_MS
        total_ms = len(self._speech) * BLOCK_MS
        reason = ""
        if silence_ms >= self.required_silence_ms(partial_text):
            reason = "silence"
        elif total_ms >= self.config.max_utterance_ms:
            reason = "max_length"
        if not reason:
            return None
        voiced_ms = self._voiced_blocks * BLOCK_MS
        audio = b"".join(self._speech)
        timing = dict(self._timing)
        timing["end_of_turn"] = now
        self.reset()
        if voiced_ms < self.config.min_voiced_ms:
            return ("discarded", "too_short")
        return ("utterance", Utterance(audio=audio, voiced_ms=voiced_ms, timing=timing, reason=reason))


def block_power(pcm16: bytes) -> float:
    """Mean power of an int16 block, full scale = 1.0."""
    if not pcm16:
        return 0.0
    try:
        samples = memoryview(pcm16).cast("h")
    except (TypeError, ValueError):
        return 0.0
    count = len(samples)
    if not count:
        return 0.0
    total = 0
    for sample in samples:
        total += sample * sample
    return total / count / (32768.0 * 32768.0)


@dataclass
class EchoGateConfig:
    margin: float = 2.5            # microphone must exceed the expected echo power by this factor (+4 dB)
    noise_factor: float = 8.0      # ... and the idle noise floor by this factor (+9 dB)
    hold_blocks: int = 7           # voiced blocks above both thresholds ...
    window_blocks: int = 10        # ... within this many recent blocks (~320 ms)
    calibration_blocks: int = 24   # settled echo blocks (~0.8 s) needed before the gate can open
    settle_seconds: float = 0.35   # ignore this long after a playback starts when learning
    stop_word_margin: float = 1.3  # energy over expected echo that confirms a stop word (+1 dB)
    reference_floor: float = 1e-6  # quieter reference blocks tell nothing about coupling
    min_noise: float = 2.5e-7      # ~ -66 dBFS


class EchoGate:
    """Tells a person's voice from Jarvis's own echo while he is speaking.

    The gate learns the coupling between what is played and what returns
    into the microphone (close to zero with a headset, large with speakers)
    and reports speech only when the microphone is clearly louder than that
    echo could be.  It is an energy gate, not an echo canceller: a voice
    that is quieter than the echo cannot be detected.
    """

    def __init__(self, monitor, config: EchoGateConfig | None = None):
        self.monitor = monitor
        self.config = config or EchoGateConfig()
        self.coupling = 0.0          # learned power ratio microphone/reference
        self.calibrated_blocks = 0
        self.noise = self.config.min_noise
        self._recent: deque[bool] = deque(maxlen=self.config.window_blocks)
        self._above_recent: deque[tuple[float, bool]] = deque(maxlen=40)
        self.last_decision: dict = {}

    def observe_idle(self, power: float, is_speech: bool) -> None:
        """Track the room noise floor while nobody speaks."""
        if is_speech or power <= 0:
            return
        if power < self.noise:
            self.noise = max(self.config.min_noise, power)
        else:
            self.noise += (power - self.noise) * 0.02

    def reset_window(self) -> None:
        self._recent.clear()

    @property
    def calibrated(self) -> bool:
        return self.calibrated_blocks >= self.config.calibration_blocks

    def expected_echo(self, now: float) -> float:
        return self.coupling * self.monitor.reference_power(now)

    def update(self, power: float, is_speech: bool, now: float) -> bool:
        """Feed one microphone block captured while Jarvis is speaking."""
        config = self.config
        reference = self.monitor.reference_power(now)
        noise_threshold = self.noise * config.noise_factor
        # The echo of a new playback reaches the microphone only after the
        # device/room delay (~230 ms measured on the MiniFuse loop).  Blocks
        # from that gap would teach the gate a far too small coupling, after
        # which Jarvis's normal echo looked like a person (false barge-in
        # found on the bench), so they are never used for learning.
        settled = now - self.monitor.started_at() >= config.settle_seconds
        if reference > config.reference_floor:
            ratio = power / reference
            if not self.calibrated:
                if settled:
                    # Learn the loudest return seen so far as the coupling.
                    self.coupling = max(self.coupling, ratio)
                    self.calibrated_blocks += 1
                self._recent.append(False)
                self.last_decision = {"calibrating": True, "coupling_db": _db(self.coupling)}
                return False
            if settled and ratio <= self.coupling * config.margin:
                # Still explainable by echo: follow slow changes both ways.
                target = max(ratio, self.coupling * 0.999)
                self.coupling += (target - self.coupling) * (0.2 if ratio > self.coupling else 0.002)
        if not self.calibrated:
            # Without a learned coupling nothing can be told apart: the stop
            # words remain the only way to interrupt until then.
            self._recent.append(False)
            self.last_decision = {"calibrating": True, "coupling_db": _db(self.coupling)}
            return False
        echo_threshold = self.coupling * reference * config.margin
        above = power > max(echo_threshold, noise_threshold)
        # A stop word is already a strong hint, so it needs less proof than
        # free speech: energy just above the expected echo is enough.
        above_soft = power > max(self.coupling * reference * config.stop_word_margin, noise_threshold)
        self._above_recent.append((now, above_soft))
        self._recent.append(bool(above and is_speech))
        confirmed = sum(self._recent) >= config.hold_blocks
        self.last_decision = {
            "power_db": _db(power), "echo_db": _db(self.coupling * reference),
            "noise_db": _db(self.noise), "coupling_db": _db(self.coupling),
            "above": above, "speech": is_speech, "confirmed": confirmed,
        }
        return confirmed

    def user_energy_recent(self, now: float, window: float = 0.8, blocks: int = 3) -> bool:
        """Was there energy that echo cannot explain shortly before ``now``?

        Used to confirm a stop word: the small stop-word recogniser hears
        Jarvis's own voice too, so a word is accepted only together with
        sound that did not come from him.
        """
        if not self.calibrated:
            return True  # nothing learned yet: do not block the stop words
        return sum(1 for stamp, above in self._above_recent if above and now - stamp <= window) >= blocks


def _db(power: float) -> float:
    return round(10.0 * math.log10(power), 1) if power > 0 else -120.0
