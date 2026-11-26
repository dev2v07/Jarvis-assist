import sounddevice as sd
import soundfile as sf
import io
import tempfile
import os
import threading
import time
from pathlib import Path
try:
    from .voice_models import VoiceModelManager
except ImportError:  # legacy scripts import this module from voice_engine directly
    from voice_models import VoiceModelManager
try:
    from .xtts_engine import XTTS_FISH
except ImportError:  # legacy scripts import this module from voice_engine directly
    from xtts_engine import XTTS_FISH
def _setting(key: str, default: str = "") -> str:
    """Process env or the saved runtime config (Settings window switches)."""
    try:
        from .runtime_settings import setting
    except ImportError:  # legacy scripts import this module directly
        try:
            from runtime_settings import setting
        except ImportError:
            return str(os.getenv(key, default) or default).strip()
    return setting(key, default) or default


# Coqui TTS (with torch) is imported only when the local voice is really
# needed: importing it at start-up took ~10 of the backend's 13 s.
TTS = None
TTS_IMPORT_ERROR = None
import logging

logger = logging.getLogger("jarvis.voice")

# Load XTTS lazily so the backend can start while the voice model is warming up.
_tts = None
_voice_models = VoiceModelManager(Path(__file__).resolve().parent.parent)
TTS_MODEL = os.getenv("JARVIS_TTS_MODEL", "tts_models/multilingual/multi-dataset/xtts_v2")
VOICE_SAMPLE = os.getenv(
    "JARVIS_VOICE_SAMPLE",
    str(Path(__file__).resolve().parent / "sound" / "Да сэр.wav"),
)


def _get_tts():
    global _tts, TTS, TTS_IMPORT_ERROR
    if TTS is None and TTS_IMPORT_ERROR is None:
        try:
            from TTS.api import TTS as _TTS

            TTS = _TTS
        except Exception as error:  # optional native package may fail on missing data
            TTS_IMPORT_ERROR = error
    if TTS is None:
        raise RuntimeError(f"TTS dependency is unavailable: {TTS_IMPORT_ERROR}")
    if _tts is None:
        _tts = TTS(TTS_MODEL)
    return _tts


def voice_models_status():
    status = _voice_models.status()
    status["offline_voice"] = {
        **XTTS_FISH.status(),
        "fallback_enabled": _fallback_enabled(),
        "last_engine": LAST_ENGINE.get("engine", ""),
        "fallback_reason": LAST_ENGINE.get("reason", ""),
        "fish_paused_seconds": max(0, round(_FISH_STATE["down_until"] - time.monotonic())),
    }
    return status


# --- Voice 2.0 stage 1: Fish -> local XTTS (Fish voice) fallback ---------
# When Fish Audio cannot answer (no network, timeout, quota, missing key) the
# same sentence is spoken by the local XTTS clone of the Jarvis Fish voice, so
# a model answer is never silently lost.  After a Fish failure Fish is not
# retried for a short pause, so every following sentence does not wait for
# another network timeout.  JARVIS_TTS_OFFLINE_FALLBACK=off restores the old
# behaviour (error, no audio).
LAST_ENGINE = {"engine": "", "reason": ""}
_FISH_STATE = {"down_until": 0.0}


def warmup_offline_voice() -> None:
    """Load the local voice in the background (costs ~2-3 GB RAM)."""
    XTTS_FISH.warmup_async()


if str(os.getenv("JARVIS_XTTS_PRELOAD", "") or "").strip().lower() in {"1", "on", "true", "yes"}:
    warmup_offline_voice()


def _fallback_enabled() -> bool:
    return _setting("JARVIS_TTS_OFFLINE_FALLBACK", "on").lower() not in {
        "0", "off", "false", "no",
    }


def _fish_pause_seconds() -> float:
    try:
        return max(5.0, min(900.0, float(os.getenv("JARVIS_FISH_RETRY_PAUSE", "60"))))
    except (TypeError, ValueError):
        return 60.0


def _synthesize_xtts_fish(text: str, reason: str):
    audio, rate = XTTS_FISH.synthesize(text)
    LAST_ENGINE.update(engine="xtts_fish", reason=reason)
    return audio, rate


def _synthesize_fish_with_fallback(text: str, profile: str):
    fallback = _fallback_enabled() and profile == "jarvis"
    if fallback and time.monotonic() < _FISH_STATE["down_until"]:
        return _synthesize_xtts_fish(text, "fish_paused")
    try:
        audio_bytes = _voice_models.synthesize_fish(text, profile=profile)
    except Exception as error:
        if not fallback:
            raise
        _FISH_STATE["down_until"] = time.monotonic() + _fish_pause_seconds()
        logger.warning("voice.tts.fish_failed -> xtts_fish error=%s", type(error).__name__)
        return _synthesize_xtts_fish(text, "fish_failed")
    _FISH_STATE["down_until"] = 0.0
    LAST_ENGINE.update(engine="fish", reason="")
    return sf.read(io.BytesIO(audio_bytes), dtype="float32")


def select_voice_model(model_id: str):
    return _voice_models.select(model_id)


def close_voice_models():
    _voice_models.close()


# Timing of the most recent synthesized playback (Voice Mode 2.0).  The
# voice runtime uses it to estimate which sentences were actually heard when
# the user interrupts; it never contains text or audio.
LAST_PLAYBACK = {"started_at": 0.0, "duration": 0.0, "seq": 0}


def _play_audio(audio, sr: int):
    if hasattr(audio, "detach"):
        audio = audio.detach().cpu().numpy()
    LAST_PLAYBACK["started_at"] = time.monotonic()
    LAST_PLAYBACK["duration"] = len(audio) / float(sr) if sr else 0.0
    LAST_PLAYBACK["seq"] = int(LAST_PLAYBACK.get("seq", 0)) + 1
    _playback_monitor_begin(audio, sr)
    try:
        sd.play(audio, sr)
        waiter = threading.Thread(target=sd.wait, name="jarvis-tts-wait", daemon=True)
        waiter.start()
        playback_timeout = max(8.0, min(45.0, len(audio) / float(sr) + 8.0))
        waiter.join(timeout=playback_timeout)
        if waiter.is_alive():
            sd.stop()
    finally:
        _playback_monitor_end()


def _playback_monitor_begin(audio, sr) -> None:
    try:
        from .playback import MONITOR
    except ImportError:  # legacy scripts import this module directly
        try:
            from playback import MONITOR
        except ImportError:
            return
    MONITOR.begin(audio, sr)


def _playback_monitor_end() -> None:
    try:
        from .playback import MONITOR
    except ImportError:
        try:
            from playback import MONITOR
        except ImportError:
            return
    MONITOR.end()


def synthesize(text: str, model_id: str | None = None):
    """Synthesize ``text`` with the selected voice and return ``(audio, rate)``.

    Split from playback so one sentence can be prepared while the previous
    one is still playing, and so a cancelled turn is never played after a
    slow synthesis (Voice Mode 2.0).  ``speak`` keeps its old behaviour.
    """
    selected_id = model_id or _voice_models.selected_id
    if selected_id in {"fish_jarvis", "fish_dean"}:
        profile = "dean" if selected_id == "fish_dean" else "jarvis"
        return _synthesize_fish_with_fallback(text, profile)

    if not os.getenv("JARVIS_VOICE_SAMPLE"):
        # The local "Jarvis" voice is the XTTS clone of the Fish recordings
        # (owner decision 2026-11-25), not the film clip sample.
        return _synthesize_xtts_fish(text, "selected")

    sample = Path(VOICE_SAMPLE)
    if not sample.is_file():
        raise FileNotFoundError(f"Voice sample not found: {sample}")
    path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            path = f.name
        _get_tts().tts_to_file(
            text=text,
            speaker_wav=str(sample),
            language="ru",
            file_path=path,
        )
        return sf.read(path)
    finally:
        if path:
            try:
                Path(path).unlink(missing_ok=True)
            except OSError:
                pass


def play(audio, sr: int) -> None:
    """Play already synthesized audio; blocks until it ends or is stopped."""
    _play_audio(audio, sr)


# --- Voice 2.0 stage 6: Fish streaming playback ---------------------------
STREAM_STOP = threading.Event()


def streaming_enabled(model_id: str | None = None) -> bool:
    """Fish stream for the Jarvis Fish voice unless switched off or Fish is paused."""
    selected = model_id or _voice_models.selected_id
    return (
        selected == "fish_jarvis"
        and _setting("JARVIS_FISH_STREAM", "on").lower() not in {"0", "off", "false", "no"}
        and time.monotonic() >= _FISH_STATE["down_until"]
    )


def stop_stream() -> None:
    """Stop a streaming playback now (barge-in / stop word)."""
    STREAM_STOP.set()


def play_fish_stream(text: str, on_audio_start=None, cancelled=None, rate: int = 44100) -> bool:
    """Play Fish audio while it is still being generated.

    Returns True when audio was played (possibly stopped early).  Raises when
    Fish fails before the first chunk, so the caller can use the normal path
    (which falls back to the local voice).  A failure in the middle ends the
    playback; what was already heard stays heard.
    """
    import numpy as np

    try:
        from .playback import MONITOR
    except ImportError:  # legacy scripts
        from playback import MONITOR
    STREAM_STOP.clear()
    chunks = _voice_models.stream_fish_pcm(text, profile="jarvis", sample_rate=rate)
    first = next(chunks)  # raises on Fish/network failure before any sound
    if cancelled is not None and cancelled():
        chunks.close()
        return True
    played_samples = 0
    rest = b""
    stream = sd.RawOutputStream(samplerate=rate, channels=1, dtype="int16")
    stream.start()
    MONITOR.begin_stream(rate)
    LAST_PLAYBACK["started_at"] = time.monotonic()
    LAST_PLAYBACK["duration"] = 0.0
    LAST_PLAYBACK["seq"] = int(LAST_PLAYBACK.get("seq", 0)) + 1
    LAST_ENGINE.update(engine="fish_stream", reason="")
    if on_audio_start is not None:
        on_audio_start()
    try:
        pending = first
        while True:
            if STREAM_STOP.is_set() or (cancelled is not None and cancelled()):
                stream.abort()
                break
            data = rest + pending
            usable = len(data) - (len(data) % 2)
            rest = data[usable:]
            if usable:
                stream.write(data[:usable])
                samples = np.frombuffer(data[:usable], dtype="<i2").astype("float32") / 32768.0
                MONITOR.extend(samples)
                played_samples += len(samples)
                LAST_PLAYBACK["duration"] = played_samples / float(rate)
            try:
                pending = next(chunks)
            except StopIteration:
                break
            except Exception as error:  # noqa: BLE001 - mid-stream network failure
                logger.warning("voice.tts.fish_stream_broken error=%s", type(error).__name__)
                break
        if not STREAM_STOP.is_set():
            stream.stop()  # waits until the buffered audio is played
    finally:
        try:
            chunks.close()
        except Exception:  # noqa: BLE001
            pass
        stream.close()
        MONITOR.end()
        _FISH_STATE["down_until"] = 0.0
    return True


def speak(text: str, model_id: str | None = None):
    selected_id = model_id or _voice_models.selected_id
    if selected_id in {"fish_jarvis", "fish_dean"} or not os.getenv("JARVIS_VOICE_SAMPLE"):
        audio, sample_rate = synthesize(text, model_id=selected_id)
        _play_audio(audio, sample_rate)
        return

    sample = Path(VOICE_SAMPLE)
    if not sample.is_file():
        raise FileNotFoundError(f"Voice sample not found: {sample}")

    path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            path = f.name

        _get_tts().tts_to_file(
            text=text,
            speaker_wav=str(sample),
            language="ru",
            file_path=path,
        )

        audio, sr = sf.read(path)
        _play_audio(audio, sr)
    finally:
        if path:
            try:
                Path(path).unlink(missing_ok=True)
            except OSError:
                pass
