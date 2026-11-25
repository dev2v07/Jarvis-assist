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
    from TTS.api import TTS
    TTS_IMPORT_ERROR = None
except Exception as error:  # optional native package may fail on missing data
    TTS = None
    TTS_IMPORT_ERROR = error

# Load XTTS lazily so the backend can start while the voice model is warming up.
_tts = None
_voice_models = VoiceModelManager(Path(__file__).resolve().parent.parent)
TTS_MODEL = os.getenv("JARVIS_TTS_MODEL", "tts_models/multilingual/multi-dataset/xtts_v2")
VOICE_SAMPLE = os.getenv(
    "JARVIS_VOICE_SAMPLE",
    str(Path(__file__).resolve().parent / "sound" / "Да сэр.wav"),
)


def _get_tts():
    global _tts
    if TTS is None:
        raise RuntimeError(f"TTS dependency is unavailable: {TTS_IMPORT_ERROR}")
    if _tts is None:
        _tts = TTS(TTS_MODEL)
    return _tts


def voice_models_status():
    return _voice_models.status()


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
        audio_bytes = _voice_models.synthesize_fish(text, profile=profile)
        return sf.read(io.BytesIO(audio_bytes), dtype="float32")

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


def speak(text: str, model_id: str | None = None):
    selected_id = model_id or _voice_models.selected_id
    if selected_id in {"fish_jarvis", "fish_dean"}:
        profile = "dean" if selected_id == "fish_dean" else "jarvis"
        audio_bytes = _voice_models.synthesize_fish(text, profile=profile)
        audio, sample_rate = sf.read(io.BytesIO(audio_bytes), dtype="float32")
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
