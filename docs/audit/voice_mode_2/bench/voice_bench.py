"""Voice Mode 2.0 measurement rig (Phase C).

Runs the real VoiceRuntime (real Silero VAD, Vosk STT, the configured LLM
provider, the selected TTS and real sounddevice capture/playback) on an
ISOLATED temporary profile.  The "user" is a recorded utterance played into an
audio device; the runtime listens on the matching input.

Device mode used in Phase C
  --in 2 --out 5   MiniFuse LOOPBACK: a digital device loop.  Real audio
                   streams and device latency, but NOT a room: there is no
                   human voice, no loudspeaker and no microphone acoustics.
                   Jarvis's own speech returns into the input scaled by
                   --echo-gain (1.0 = as loud as he plays, 0.01 = -40 dB,
                   roughly a headset), which is how echo is exercised.

Nothing here is a live-microphone acceptance test.  Results are written as
JSON next to this file; they contain timings and counters only, never audio,
transcripts or keys.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
BACKEND = REPO / "backend"
TERMINAL = {"completed", "interrupted", "cancelled", "failed"}


def _prepare_environment(profile: Path) -> None:
    # Provider/TTS settings are read from the real runtime config INTO THIS
    # PROCESS ONLY; nothing is copied to disk and nothing is printed.
    real_env = BACKEND / "config" / ".env"
    if real_env.is_file():
        for raw in real_env.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
    os.environ["JARVIS_DATA_HOME"] = str(profile / "data")
    os.environ["JARVIS_CONFIG_HOME"] = str(profile / "config")
    os.environ["JARVIS_STATE_DB_PATH"] = str(profile / "data" / "bench_state.sqlite3")
    os.environ["JARVIS_UI_SETTINGS_FILE"] = str(profile / "ui.ini")
    os.environ["JARVIS_API_PORT"] = "8798"
    (profile / "data").mkdir(parents=True, exist_ok=True)
    (profile / "config").mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(BACKEND))


class UserVoice:
    """Plays a recorded utterance into the capture path (own output stream)."""

    def __init__(self, device: int):
        import sounddevice as sd
        import soundfile as sf

        self.sd, self.sf, self.device = sd, sf, device
        self.last_start = 0.0
        self.last_end = 0.0

    def say(self, path: Path, gain: float = 1.0, block: bool = True) -> float:
        data, rate = self.sf.read(str(path), dtype="float32")
        if data.ndim > 1:
            data = data.mean(axis=1)
        data = (data * gain).reshape(-1, 1)
        started = threading.Event()
        position = [0]
        done = threading.Event()

        def callback(outdata, frames, time_info, status):
            chunk = data[position[0]:position[0] + frames]
            outdata[:len(chunk)] = chunk
            if len(chunk) < frames:
                outdata[len(chunk):] = 0
                raise self.sd.CallbackStop()
            position[0] += frames

        def run():
            # Callback stream: no blocking PortAudio write from a second
            # thread while the runtime stops its own playback (a blocking
            # MME write next to sd.stop() crashed the bench process).
            with self.sd.OutputStream(samplerate=rate, channels=1, device=self.device, dtype="float32",
                                      callback=callback, finished_callback=done.set):
                self.last_start = time.monotonic()
                started.set()
                done.wait(len(data) / float(rate) + 5.0)
            self.last_end = time.monotonic()

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        started.wait(2.0)
        if block:
            thread.join()
        return len(data) / float(rate)


class InputTap:
    """Second reader of the capture device: measures when sound really stops."""

    def __init__(self, device: int):
        import numpy as np
        import sounddevice as sd

        self.np = np
        self.levels: list[tuple[float, float]] = []
        self.stream = sd.InputStream(
            samplerate=16000, channels=1, device=device, dtype="float32", blocksize=160,
            callback=self._callback,
        )
        self.stream.start()

    def _callback(self, indata, frames, time_info, status):
        self.levels.append((time.monotonic(), float(self.np.sqrt(self.np.mean(indata ** 2)))))

    def silence_after(self, moment: float, threshold: float = 0.004, hold: float = 0.15):
        """First time after ``moment`` when the level stays below threshold."""
        quiet_since = None
        for stamp, level in list(self.levels):
            if stamp < moment:
                continue
            if level < threshold:
                quiet_since = quiet_since or stamp
                if stamp - quiet_since >= hold:
                    return quiet_since
            else:
                quiet_since = None
        return None

    def close(self):
        self.stream.stop()
        self.stream.close()


def build_runtime(in_dev: int, out_dev: int, echo_gain: float):
    import sounddevice as sd

    sd.default.device = (in_dev, out_dev)
    if echo_gain != 1.0:
        # Coupling control for the device loop: Jarvis's playback is scaled
        # before it reaches the loop, which emulates how much of his voice
        # leaks back into the microphone.  The echo gate still receives the
        # unscaled audio as its reference, exactly as in the real app.
        original_play = sd.play

        def scaled_play(data, *args, **kwargs):
            return original_play(data * echo_gain, *args, **kwargs)

        sd.play = scaled_play

    from services.chat_store import ChatStore
    from services.knowledge_search_service import KnowledgeSearchService
    from services.local_response_service import LocalResponseService
    from services.voice_runtime import VoiceRuntime
    from services.voice_session_manager import VoiceSessionManager

    store = ChatStore(Path(os.environ["JARVIS_STATE_DB_PATH"]))
    store.create_session("Voice bench", chat_id="bench")
    store.create_session("Voice bench 2", chat_id="bench2")
    sessions = VoiceSessionManager()
    knowledge = KnowledgeSearchService(BACKEND, LocalResponseService(BACKEND))
    runtime = VoiceRuntime(BACKEND, chat_store=store, voice_sessions=sessions, knowledge_search_service=knowledge)
    sessions.start(source="chat", chat_id="bench")
    runtime._device_index = in_dev
    runtime.start()
    return runtime, store, sessions


def wait_for(predicate, timeout: float, step: float = 0.02) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(step)
    return False


def known_turns(sessions) -> set:
    return {turn["turn_id"] for turn in sessions.recent_turns()}


def wait_turns(runtime, sessions, known: set, timeout: float = 90.0, quiet: float = 2.5, first: float = 20.0):
    """Follow every turn created after ``known`` until all are settled.

    One user utterance can legitimately become two turns (a pause between two
    sentences); the last one is the turn that answers.  Returns the new turn
    ids in creation order (empty when nothing was recognised).
    """
    if not wait_for(lambda: any(t["turn_id"] not in known for t in sessions.recent_turns()), first):
        return []
    deadline = time.monotonic() + timeout
    last_change = time.monotonic()
    seen: list[str] = []
    while time.monotonic() < deadline:
        new = [t["turn_id"] for t in sessions.recent_turns() if t["turn_id"] not in known]
        if new != seen:
            seen, last_change = new, time.monotonic()
        settled = all((sessions.get_turn(t) or {}).get("status") in TERMINAL for t in seen)
        if settled and not runtime._speaking.is_set() and time.monotonic() - last_change >= quiet:
            break
        time.sleep(0.05)
    time.sleep(0.4)   # let the device-loop tail drain before the next utterance
    return seen


def describe_turn(runtime, sessions, store, turn_id: str, user_end: float) -> dict:
    marks = dict((runtime._turn_marks or {}).get(turn_id, {}))
    derived = runtime._derive_metrics(marks)
    turn = sessions.get_turn(turn_id) or {}
    derived["status"] = turn.get("status")
    derived["cancel_reason"] = turn.get("cancel_reason")
    if marks.get("speech_ended") and user_end:
        # How long after the real end of the user's audio the VAD still heard speech.
        derived["vad_tail_ms"] = round((marks["speech_ended"] - user_end) * 1000, 1)
    for key in ("end_of_turn", "llm_first_token", "audio_started", "audio_ended"):
        if marks.get(key) and user_end:
            derived[f"user_end_to_{key}_ms"] = round((marks[key] - user_end) * 1000, 1)
    answer = store.get_message(f"voice:{turn_id}:assistant") or {}
    derived["answer_chars"] = len(str(answer.get("content") or ""))
    derived["answer_source"] = answer.get("source")
    derived["user_chars"] = len(str((store.get_message(f"voice:{turn_id}:user") or {}).get("content") or ""))
    derived["barge_in_utterance"] = bool(marks.get("barge_in"))
    return derived


def scenario_dialogue(runtime, sessions, store, user: UserVoice, utterances: list[Path], label: str) -> list[dict]:
    results = []
    for path in utterances:
        known = known_turns(sessions)
        user.say(path)
        user_end = user.last_end
        turn_ids = wait_turns(runtime, sessions, known)
        entry = {"utterance": path.name, "label": label, "turns": len(turn_ids)}
        if not turn_ids:
            entry["error"] = "no turn was created (speech not recognised)"
        else:
            entry.update(describe_turn(runtime, sessions, store, turn_ids[-1], user_end))
            if len(turn_ids) > 1:
                entry["earlier_turns"] = [
                    {k: v for k, v in describe_turn(runtime, sessions, store, t, user_end).items()
                     if k in {"status", "cancel_reason", "user_chars", "barge_in_utterance"}}
                    for t in turn_ids[:-1]
                ]
        results.append(entry)
        print(json.dumps({k: v for k, v in entry.items() if k != "segments"}, ensure_ascii=False))
    return results


def _wait_status(sessions, known: set, target: str, timeout: float) -> str | None:
    found = [None]

    def reached():
        current = sessions.status().get("current_turn") or {}
        if current.get("turn_id") not in known and current.get("status") == target:
            found[0] = current["turn_id"]
            return True
        return False

    return found[0] if wait_for(reached, timeout, 0.005) else None


def scenario_stop(runtime, sessions, store, user: UserVoice, tap: InputTap, question: Path, phase: str) -> dict:
    """Stop button during generation or during playback."""
    known = known_turns(sessions)
    user.say(question)
    result = {"scenario": f"stop_during_{phase}"}
    turn_id = _wait_status(sessions, known, "generating" if phase == "generation" else "speaking", 60.0)
    if turn_id is None:
        result["error"] = "turn never reached the target status"
        wait_turns(runtime, sessions, known)
        return result
    if phase == "playback":
        wait_for(lambda: runtime._speaking.is_set(), 30.0, 0.005)
        time.sleep(1.2)
    else:
        time.sleep(0.15)
    issued = time.monotonic()
    runtime.cancel_current_turn("user_stop")
    result["cancel_call_ms"] = round((time.monotonic() - issued) * 1000, 1)
    wait_for(lambda: not runtime._speaking.is_set(), 10.0, 0.005)
    result["stop_to_playback_flag_off_ms"] = round((time.monotonic() - issued) * 1000, 1)
    time.sleep(2.5)
    quiet = tap.silence_after(issued)
    if phase == "playback":
        result["stop_to_real_silence_ms"] = round((quiet - issued) * 1000, 1) if quiet else None
    turn = sessions.get_turn(turn_id) or {}
    result["status"] = turn.get("status")
    result["late_speech_after_stop"] = bool(runtime._speaking.is_set())
    answer = store.get_message(f"voice:{turn_id}:assistant") or {}
    result["answer_source"] = answer.get("source")
    result["answer_chars"] = len(str(answer.get("content") or ""))
    # The next utterance must be accepted right away.
    known = known_turns(sessions)
    user.say(question.parent / "q_time.wav")
    after = wait_turns(runtime, sessions, known)
    result["next_utterance_answered"] = bool(after) and (sessions.get_turn(after[-1]) or {}).get("status") == "completed"
    print(json.dumps(result, ensure_ascii=False))
    return result


def scenario_barge(runtime, sessions, store, user: UserVoice, tap: InputTap, question: Path,
                   interruption: Path, delay: float, name: str, gain: float = 1.0) -> dict:
    """The user starts talking while Jarvis is speaking."""
    known = known_turns(sessions)
    user.say(question)
    result = {"scenario": name, "interruption": interruption.name, "delay_s": delay, "user_gain": gain}
    turn_id = _wait_status(sessions, known, "speaking", 60.0)
    if turn_id is None:
        result["error"] = "answer never started"
        wait_turns(runtime, sessions, known)
        return result
    wait_for(lambda: runtime._speaking.is_set(), 30.0, 0.005)
    time.sleep(delay)
    known_before = known_turns(sessions)
    user.say(interruption, gain=gain, block=False)
    spoke_at = user.last_start
    stopped = wait_for(lambda: not runtime._speaking.is_set(), 6.0, 0.003)
    result["playback_stopped"] = stopped
    if stopped and spoke_at:
        result["user_start_to_playback_stop_ms"] = round((time.monotonic() - spoke_at) * 1000, 1)
    quiet = tap.silence_after(spoke_at + (len(interruption.read_bytes()) / 32000.0))
    after = wait_turns(runtime, sessions, known_before, timeout=90.0)
    turn = sessions.get_turn(turn_id) or {}
    result["old_turn_status"] = turn.get("status")
    result["old_turn_reason"] = turn.get("cancel_reason")
    old_answer = store.get_message(f"voice:{turn_id}:assistant") or {}
    result["old_answer_source"] = old_answer.get("source")
    result["old_answer_chars"] = len(str(old_answer.get("content") or ""))
    result["new_turns"] = len(after)
    if after:
        newest = sessions.get_turn(after[-1]) or {}
        result["new_turn_status"] = newest.get("status")
        result["new_turn_user_chars"] = len(str((store.get_message(f"voice:{after[-1]}:user") or {}).get("content") or ""))
    result["stats"] = dict(getattr(runtime, "_voice_stats", {}) or {})
    print(json.dumps(result, ensure_ascii=False))
    return result


def scenario_echo_only(runtime, sessions, store, user: UserVoice, question: Path, count: int) -> dict:
    """Jarvis answers while nobody interrupts: any interruption is a false one."""
    false_interrupts, completed, answered = 0, 0, 0
    for _ in range(count):
        known = known_turns(sessions)
        user.say(question)
        turn_ids = wait_turns(runtime, sessions, known)
        if not turn_ids:
            continue
        answered += 1
        turn = sessions.get_turn(turn_ids[-1]) or {}
        if turn.get("status") == "completed":
            completed += 1
        if turn.get("cancel_reason") in {"barge_in", "superseded"} or len(turn_ids) > 1:
            false_interrupts += 1
    result = {"scenario": "echo_only", "answers": answered, "completed": completed,
              "false_interruptions": false_interrupts, "stats": dict(getattr(runtime, "_voice_stats", {}) or {})}
    print(json.dumps(result, ensure_ascii=False))
    return result


def scenario_switch_chat(runtime, sessions, store, user: UserVoice, question: Path) -> dict:
    """Chat is switched while Jarvis is speaking (same as the UI does: stop + new session)."""
    known = known_turns(sessions)
    user.say(question)
    result = {"scenario": "switch_chat_while_speaking"}
    turn_id = _wait_status(sessions, known, "speaking", 60.0)
    if turn_id is None:
        result["error"] = "answer never started"
        return result
    time.sleep(1.0)
    runtime.stop()
    sessions.start(source="chat", chat_id="bench2")
    runtime.start()
    time.sleep(1.0)
    answer = store.get_message(f"voice:{turn_id}:assistant") or {}
    result["old_answer_chat"] = answer.get("chat_id")
    result["old_answer_source"] = answer.get("source")
    result["rows_in_new_chat"] = len(store.list_messages("bench2"))
    result["speaking_after_switch"] = bool(runtime._speaking.is_set())
    print(json.dumps(result, ensure_ascii=False))
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--in", dest="in_dev", type=int, required=True)
    parser.add_argument("--out", dest="out_dev", type=int, required=True)
    parser.add_argument("--echo-gain", type=float, default=1.0)
    parser.add_argument("--label", default="run")
    parser.add_argument("--samples", default=str(HERE / "samples"))
    parser.add_argument("--warmup", default="")
    parser.add_argument("--dialogue", nargs="*", default=[])
    parser.add_argument("--repeat", type=int, default=1, help="repeat the dialogue list")
    parser.add_argument("--stop", action="store_true")
    parser.add_argument("--barge", action="store_true")
    parser.add_argument("--echo-only", type=int, default=0)
    parser.add_argument("--switch-chat", action="store_true")
    parser.add_argument("--env", nargs="*", default=[], help="KEY=VALUE overrides for this run")
    args = parser.parse_args()

    for pair in args.env:
        key, value = pair.split("=", 1)
        os.environ[key] = value
    profile = Path(tempfile.mkdtemp(prefix="jarvis_voice_bench_"))
    _prepare_environment(profile)
    samples = Path(args.samples)
    results_dir = HERE / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(results_dir / f"{args.label}.log", mode="w", encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s.%(msecs)03d %(name)s %(message)s", "%H:%M:%S"))
    voice_log = logging.getLogger("jarvis.voice")
    voice_log.setLevel(logging.INFO)
    voice_log.addHandler(handler)

    runtime, store, sessions = build_runtime(args.in_dev, args.out_dev, args.echo_gain)
    user = UserVoice(args.out_dev)
    tap = InputTap(args.in_dev)
    report = {
        "label": args.label, "in": args.in_dev, "out": args.out_dev, "echo_gain": args.echo_gain,
        "stt_engine": runtime._stt_engine_name(), "env": args.env,
        "settings": runtime.voice_settings(), "dialogue": [], "scenarios": [],
    }
    threads_at_start = threading.active_count()
    try:
        if not wait_for(lambda: "слушаю" in str(runtime._phase), 60.0):
            report["error"] = f"runtime did not start listening: {runtime._last_error or runtime._phase}"
        else:
            time.sleep(1.0)
            if args.warmup:
                # One discarded utterance: loads models so cold start is
                # reported separately from steady-state latency.
                known = known_turns(sessions)
                began = time.monotonic()
                user.say(samples / args.warmup)
                warm = wait_turns(runtime, sessions, known, timeout=180.0)
                report["warmup"] = {"recognised": bool(warm), "seconds": round(time.monotonic() - began, 1)}
                if warm:
                    report["warmup"].update(describe_turn(runtime, sessions, store, warm[-1], user.last_end))
                print(json.dumps({k: v for k, v in report["warmup"].items() if k != "segments"}, ensure_ascii=False))
            for _ in range(max(1, args.repeat)):
                if args.dialogue:
                    report["dialogue"] += scenario_dialogue(
                        runtime, sessions, store, user, [samples / name for name in args.dialogue], args.label
                    )
            if args.stop:
                question = samples / "q_long.wav"
                report["scenarios"].append(scenario_stop(runtime, sessions, store, user, tap, question, "generation"))
                report["scenarios"].append(scenario_stop(runtime, sessions, store, user, tap, question, "playback"))
            if args.barge:
                q = samples / "q_long.wav"
                report["scenarios"].append(scenario_barge(runtime, sessions, store, user, tap, q, samples / "barge_new.wav", 0.3, "barge_start"))
                report["scenarios"].append(scenario_barge(runtime, sessions, store, user, tap, q, samples / "barge_new.wav", 4.0, "barge_middle"))
                report["scenarios"].append(scenario_barge(runtime, sessions, store, user, tap, q, samples / "q_change.wav", 4.0, "barge_change_topic"))
                report["scenarios"].append(scenario_barge(runtime, sessions, store, user, tap, q, samples / "stop_word.wav", 3.0, "barge_stop_word"))
                report["scenarios"].append(scenario_barge(runtime, sessions, store, user, tap, samples / "q_story.wav", samples / "barge_new.wav", 6.0, "barge_long_answer"))
            if args.echo_only:
                report["scenarios"].append(scenario_echo_only(runtime, sessions, store, user, samples / "q_sky.wav", args.echo_only))
            if args.switch_chat:
                report["scenarios"].append(scenario_switch_chat(runtime, sessions, store, user, samples / "q_long.wav"))
        report["last_error"] = str(runtime._last_error or "")
        report["stats"] = dict(getattr(runtime, "_voice_stats", {}) or {})
        report["live_turns_left"] = len(sessions.live_turns())
        report["pending_answers_left"] = len(getattr(runtime, "_pending_answers", {}) or {})
        report["threads_start_end"] = [threads_at_start, threading.active_count()]
        gate = getattr(runtime, "_echo_gate", None)
        if gate is not None:
            report["echo_gate"] = {"calibrated": gate.calibrated, "coupling_db": gate.last_decision.get("coupling_db"),
                                   "noise": gate.noise}
    finally:
        tap.close()
        runtime.stop()
    out = results_dir / f"{args.label}.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("saved", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
