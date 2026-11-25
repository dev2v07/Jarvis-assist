"""Voice vs text command routing map (Voice Mode 2.0, Phase D).

For every known command phrase this script records WHICH mechanism the voice
path and the text path would use.  Nothing is executed: every executor is
replaced by a recorder, there is no microphone, no sound, no desktop action,
no provider call and no database.

Phrase sources (all already in the repository):
  * backend/voice_engine/commands.yaml (legacy intent table, every phrase);
  * a fixed list of phrases for the newer services (app commands, clock,
    plugins, Figma, Telegram, app launch/close, Windows tools, SYSADMIN,
    dictation, files, knowledge).

Usage:  python command_parity.py <repo-root> <output.json>
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]).resolve()
sys.path.insert(0, str(ROOT / "backend"))

import yaml  # noqa: E402

EXTRA_PHRASES = [
    # newer services shared with text chat
    "сверни окно", "разверни окно", "сделай скриншот", "напиши в телеграм привет",
    "который час", "какое сегодня число", "открой figma", "создай фрейм в figma",
    "открой чат с мамой", "напиши ивану", "закрой телеграм", "закрой калькулятор",
    "открой калькулятор", "запусти блокнот", "открой диспетчер задач",
    "открой диспетчер устройств", "открой настройки звука", "управление дисками",
    # SYSADMIN (text planner)
    "выключи компьютер", "перезагрузи компьютер", "выключи звук", "включи звук",
    "громкость 30", "сколько свободного места на диске c", "сколько занято оперативной памяти",
    "насколько загружен процессор", "какие характеристики у компьютера",
    "что нагружает компьютер", "как себя чувствует компьютер", "открой папку загрузки",
    "открой диск d",
    # files
    "прочитай файл notes.txt", "создай файл план.txt",
    # dictation
    "включи диктовку",
    # media / web
    "открой ютуб", "открой браузер", "включи музыку", "найди погоду в москве",
    # conversation / library (must NOT become commands)
    "расскажи анекдот", "почему небо голубое", "как приготовить борщ",
    "составь контент-план по теме музыка", "у меня есть курица что приготовить",
]


class Recorder:
    def __init__(self):
        self.hits: list[str] = []

    def __call__(self, name):
        def record(*_args, **_kwargs):
            self.hits.append(name)
            return SimpleNamespace(status="SUCCESS", message=f"[{name}]", text=f"[{name}]")
        return record


def voice_route(runtime, recorder: Recorder, text: str) -> str:
    """Run the real voice handler chain with every executor recorded."""
    import computer_control
    from services import app_command_service, telegram_service
    from services.app_control_service import APP_CONTROL
    from services.figma_mcp_service import FIGMA, FigmaService
    from services.plugin_service import PLUGINS
    from services.sysadmin_service import SYSADMIN

    recorder.hits.clear()
    sysadmin_patch = mock.patch.object(
        SYSADMIN, "execute",
        side_effect=lambda action, params=None, chat_id="default": (
            recorder.hits.append("sysadmin:" + action), SimpleNamespace(text="[sysadmin]"))[1],
    )
    sysadmin_patch.start()
    with mock.patch.object(app_command_service.APP_COMMANDS, "execute",
                           side_effect=lambda cmd: recorder("app_command:" + cmd.action)(cmd)), \
            mock.patch.object(computer_control, "run_command",
                              side_effect=lambda c: (recorder.hits.append(
                                  "legacy_intent:" + str(computer_control.find_intent(c))), True)[1]), \
            mock.patch.object(computer_control, "has_pending_confirmation", return_value=False), \
            mock.patch.object(computer_control, "get_last_command_feedback", return_value=""), \
            mock.patch.object(computer_control, "close_application_from_command",
                              side_effect=lambda c: (recorder.hits.append("close_app"), True)[1]), \
            mock.patch.object(computer_control, "open_sound_settings",
                              side_effect=lambda: recorder.hits.append("sound_settings")), \
            mock.patch.object(APP_CONTROL, "open", side_effect=recorder("app_control.open")), \
            mock.patch.object(APP_CONTROL, "open_tool", side_effect=recorder("app_control.open_tool")), \
            mock.patch.object(telegram_service.TELEGRAM, "open_chat", side_effect=recorder("telegram.open_chat")), \
            mock.patch.object(PLUGINS, "handle",
                              side_effect=lambda t: (recorder.hits.append("plugin"), SimpleNamespace(text="ok"))[1]
                              if PLUGINS.match(t) is not None else None), \
            mock.patch.object(FIGMA, "handle",
                              side_effect=lambda t: (recorder.hits.append("figma"), "ok")[1]
                              if FigmaService.parse(t) is not None else None):
        runtime._handle_transcript(text)
        queued = None
        try:
            queued = runtime._conversation_queue.get_nowait()
            runtime._conversation_queue.task_done()
        except Exception:
            pass
    sysadmin_patch.stop()
    if recorder.hits:
        return recorder.hits[0]
    if queued is not None:
        return "conversation (knowledge → model)"
    return runtime._voice_route_hint or "handled without executor"


def text_route(planner, text: str) -> str:
    steps = planner.create_plan(text)
    step = steps[0] if steps else {}
    route, action = step.get("route"), step.get("action")
    if action == "sysadmin":
        return f"sysadmin:{step.get('sysadmin_action')}"
    if route == "social":
        return "conversation (model, no library)"
    return f"{route}:{action}"


def build_runtime():
    from services.voice_runtime import VoiceRuntime

    class Probe(VoiceRuntime):
        _voice_route_hint = ""

        def _say_wav(self, filename, wait_done=True):
            self._voice_route_hint = "wav:" + Path(str(filename)).name

        def _speak_feedback(self, text):
            if not self._voice_route_hint:
                self._voice_route_hint = "spoken feedback"

        def _handle_dictation(self, command):
            starts, _ = self._dictation_phrases()
            if " ".join(command.split()).strip(" ,.!?") in starts:
                self._voice_route_hint = "dictation"
                return True
            return False

        def _handle_clock(self, command):
            from services.clock_answers import answer

            if answer(command):
                self._voice_route_hint = "clock"
                return True
            return False

        def _handle_transcript(self, text, turn_id=None):
            self._voice_route_hint = ""
            return super()._handle_transcript(text, turn_id)

    runtime = Probe(ROOT / "backend")
    runtime._enabled = False
    runtime._extract_command = lambda text: text  # an open voice session: no wake word needed
    return runtime


def main() -> int:
    from agents.planner_agent import Planner

    commands = yaml.safe_load((ROOT / "backend" / "voice_engine" / "commands.yaml").read_text(encoding="utf-8")) or {}
    phrases = [(intent, phrase) for intent, items in commands.items() for phrase in (items or [])]
    phrases += [("extra", phrase) for phrase in EXTRA_PHRASES]
    runtime = build_runtime()
    planner = Planner.__new__(Planner)
    recorder = Recorder()
    rows = []
    for source, phrase in phrases:
        text = " ".join(str(phrase).lower().split())
        try:
            voice = voice_route(runtime, recorder, text)
        except Exception as error:  # report, never hide
            voice = f"ERROR {type(error).__name__}: {error}"
        try:
            textual = text_route(planner, text)
        except Exception as error:
            textual = f"ERROR {type(error).__name__}: {error}"
        rows.append({"source": source, "phrase": text, "voice": voice, "text": textual})
    summary = Counter((row["voice"].split(":")[0], row["text"].split(":")[0]) for row in rows)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"rows": rows, "summary": [
        {"voice": k[0], "text": k[1], "count": v} for k, v in summary.most_common()
    ]}, ensure_ascii=False, indent=2), encoding="utf-8")
    print("phrases:", len(rows))
    for (voice, textual), count in summary.most_common():
        print(f"{count:4d}  voice={voice:35s} text={textual}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
