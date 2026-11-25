"""Build the Phase D.1 routing map (markdown) from command_parity_current.json.

Pure data transformation; nothing is executed.
Usage: python build_routing_map.py <parity.json> <out.md>
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

PARITY = Path(sys.argv[1])
OUT = Path(sys.argv[2])

# intent -> (catalog command id, risk, confirmation)
# risk: safe = read-only or opens something; state = changes something that is
# easy to undo; critical = power / data loss.  Confirmation: per chat, per
# command+params, one-time, TTL (see the design document, section 5).
INTENTS = {
    "shutdown": ("power.shutdown", "critical", "да"),
    "reboot": ("power.reboot", "critical", "да"),
    "sound_on": ("audio.unmute", "state", "нет"),
    "sound_off": ("audio.mute", "state", "нет"),
    "switch_to_dynamics": ("audio.output.speakers", "state", "нет"),
    "switch_to_headphones": ("audio.output.headphones", "state", "нет"),
    "music": ("media.music.open", "safe", "нет"),
    "open_music_service": ("media.music.open", "safe", "нет"),
    "music_next": ("media.next", "state", "нет"),
    "music_prev": ("media.prev", "state", "нет"),
    "music_off": ("media.stop", "state", "нет"),
    "music_save": ("media.save_track", "state", "нет"),
    "gaming_mode_on": ("mode.gaming.on", "state", "нет"),
    "gaming_mode_off": ("mode.gaming.off", "state", "нет"),
    "open_browser": ("app.open:browser", "safe", "нет"),
    "open_google": ("web.open:google", "safe", "нет"),
    "open_youtube": ("web.open:youtube", "safe", "нет"),
    "open_cubase": ("app.open:cubase", "safe", "нет"),
    "open_telegram": ("app.open:telegram", "safe", "нет"),
    "open_discord": ("app.open:discord", "safe", "нет"),
    "open_steam": ("app.open:steam", "safe", "нет"),
    "open_bible": ("web.open:bible", "safe", "нет"),
    "weather": ("info.weather", "safe", "нет"),
    "currency_dollar": ("info.currency", "safe", "нет"),
    "google_search": ("web.search", "safe", "нет"),
    "show_desktop": ("window.show_desktop", "safe", "нет"),
    "screenshot": ("app_command.screenshot", "safe", "нет"),
    "close_window": ("window.close_active", "state", "нет"),
    "close_browser": ("app.close:browser", "state", "да"),
    "close_explorer": ("window.close_explorer", "state", "нет"),
    "open_computer": ("shell.open_this_pc", "safe", "нет"),
    "open_folder": ("files.open_folder", "safe", "нет"),
    "computer_info": ("sysadmin.query (hardware/memory/disks)", "safe", "нет"),
    "open_system_settings": ("system.open_tool (settings/task/device/disk)", "safe", "нет"),
    "open_productivity": ("app.open (calc/calendar/notes/mail)", "safe", "нет"),
    "reminder": ("reminder.create (не реализовано — только печать)", "safe", "нет"),
    "thanks": ("conversation", "—", "нет"),
    "stupid": ("conversation", "—", "нет"),
    "False": ("jarvis.sleep (ключ `off:` в YAML прочитан как булево False)", "state", "нет"),
}

EXTRA = {
    "сверни окно": ("app_command.minimize", "safe", "нет"),
    "разверни окно": ("app_command.maximize", "safe", "нет"),
    "сделай скриншот": ("app_command.screenshot", "safe", "нет"),
    "напиши в телеграм привет": ("app_command.type", "state", "нет"),
    "который час": ("clock", "safe", "нет"),
    "какое сегодня число": ("clock", "safe", "нет"),
    "открой figma": ("app.open:figma", "safe", "нет"),
    "создай фрейм в figma": ("figma.command", "state", "нет"),
    "открой чат с мамой": ("telegram.open_chat", "safe", "нет"),
    "напиши ивану": ("telegram.open_chat", "safe", "нет"),
    "закрой телеграм": ("app.close:telegram", "state", "да"),
    "закрой калькулятор": ("app.close:calculator", "state", "да"),
    "открой калькулятор": ("app.open:calculator", "safe", "нет"),
    "запусти блокнот": ("app.open:notepad", "safe", "нет"),
    "открой диспетчер задач": ("system.open_tool:task_manager", "safe", "нет"),
    "открой диспетчер устройств": ("system.open_tool:device_manager", "safe", "нет"),
    "открой настройки звука": ("system.open_settings:sound", "safe", "нет"),
    "управление дисками": ("system.open_tool:disk_management", "safe", "нет"),
    "выключи компьютер": ("power.shutdown", "critical", "да"),
    "перезагрузи компьютер": ("power.reboot", "critical", "да"),
    "выключи звук": ("audio.mute", "state", "нет"),
    "включи звук": ("audio.unmute", "state", "нет"),
    "громкость 30": ("audio.volume(30)", "state", "нет"),
    "сколько свободного места на диске c": ("sysadmin.query:disks", "safe", "нет"),
    "сколько занято оперативной памяти": ("sysadmin.query:memory", "safe", "нет"),
    "насколько загружен процессор": ("sysadmin.query:cpu", "safe", "нет"),
    "какие характеристики у компьютера": ("sysadmin.query:hardware", "safe", "нет"),
    "что нагружает компьютер": ("sysadmin.query:top", "safe", "нет"),
    "как себя чувствует компьютер": ("sysadmin.query:status", "safe", "нет"),
    "открой папку загрузки": ("files.open_folder", "safe", "нет"),
    "открой диск d": ("files.open_folder:D:\\", "safe", "нет"),
    "прочитай файл notes.txt": ("files.read", "safe", "нет"),
    "создай файл план.txt": ("files.write", "state", "да"),
    "включи диктовку": ("dictation.start (только голос)", "state", "нет"),
    "открой ютуб": ("web.open:youtube", "safe", "нет"),
    "открой браузер": ("app.open:browser", "safe", "нет"),
    "включи музыку": ("media.music.open", "safe", "нет"),
    "найди погоду в москве": ("web.search", "safe", "нет"),
    "расскажи анекдот": ("conversation (+библиотека только в голосе)", "—", "нет"),
    "почему небо голубое": ("conversation (+библиотека только в голосе)", "—", "нет"),
    "как приготовить борщ": ("conversation (+библиотека только в голосе)", "—", "нет"),
    "составь контент-план по теме музыка": ("conversation", "—", "нет"),
    "у меня есть курица что приготовить": ("guided.recipes (только голос)", "—", "нет"),
}


def short(route: str) -> str:
    return route.replace("conversation (knowledge → model)", "разговор (библиотека→модель)") \
        .replace("conversation (model, no library)", "разговор (модель)") \
        .replace("legacy_intent:", "legacy:")


def verdict(expected_id: str, voice: str, text: str) -> str:
    ok_voice = not (
        ("close_app" == voice and not expected_id.startswith("app.close"))
        or (voice.startswith("app_control.open") and not expected_id.startswith(("app.open", "web.open", "media.music", "info.")))
        or (voice.startswith("app_command:") and not expected_id.startswith(("app_command", "web.search", "window.show_desktop")))
        or (voice.startswith("conversation") and not expected_id.startswith(("conversation", "guided")))
    )
    ok_text = not (
        (text.startswith("conversation") and not expected_id.startswith("conversation"))
        or (text == "sysadmin:launch_app" and not expected_id.startswith(("app.open", "shell.", "web.open")))
        or (text.startswith("sysadmin:app_command") and not expected_id.startswith(("app_command", "web.search", "window.show_desktop")))
    )
    if ok_voice and ok_text:
        return "OK"
    if not ok_voice and not ok_text:
        return "оба ✗"
    return "голос ✗" if not ok_voice else "текст ✗"


def main() -> int:
    rows = json.loads(PARITY.read_text(encoding="utf-8"))["rows"]
    lines = [
        "| # | Фраза | Ожидаемая команда | Голос сейчас | Текст сейчас | Новый общий маршрут | Риск | Подтв. | Итог сейчас |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    stats = Counter()
    for index, row in enumerate(rows, 1):
        source, phrase = row["source"], row["phrase"]
        if source == "extra":
            command, risk, confirm = EXTRA.get(phrase, ("?", "?", "?"))
            expected = command
        else:
            command, risk, confirm = INTENTS.get(source, ("?", "?", "?"))
            expected = f"{source}"
        status = verdict(command, row["voice"], row["text"])
        stats[status] += 1
        lines.append(
            f"| {index} | {phrase} | {expected} | {short(row['voice'])} | {short(row['text'])} | "
            f"`{command}` | {risk} | {confirm} | {status} |"
        )
    summary = ", ".join(f"{key}: {value}" for key, value in stats.most_common())
    OUT.write_text("Итог по 254 фразам — " + summary + "\n\n" + "\n".join(lines) + "\n", encoding="utf-8")
    print(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
