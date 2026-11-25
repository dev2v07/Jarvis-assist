import os
import sys
import logging
import webbrowser
import pyautogui
import datetime
import time
import re
import subprocess
import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from pathlib import Path
import yaml

from rapidfuzz import fuzz
from config import STORAGE_PATHS, WORKSPACE_DIR
from services.application_service import APP_ALIASES, ApplicationService
from services.filesystem_service import AmbiguousPathError, FileSystemService
from services.action_executor import WindowsActionExecutor
from services.app_control_service import APP_CONTROL
from services.window_control_service import WINDOW_CONTROL
from services.telegram_service import TELEGRAM


# ---------------------------------------------
# пути
# ---------------------------------------------

BASE_DIR = os.path.dirname(__file__)
logger = logging.getLogger("jarvis.commands")


def _commands_candidates() -> tuple[Path, ...]:
    """Resolve commands.yaml for source and PyInstaller one-dir layouts."""
    base = Path(BASE_DIR).resolve()
    meipass = Path(getattr(sys, "_MEIPASS", base))
    candidates = (
        base / "voice_engine" / "commands.yaml",
        base / "backend" / "voice_engine" / "commands.yaml",
        base.parent / "backend" / "voice_engine" / "commands.yaml",
        meipass / "voice_engine" / "commands.yaml",
        meipass / "backend" / "voice_engine" / "commands.yaml",
        Path.cwd() / "backend" / "voice_engine" / "commands.yaml",
    )
    unique: list[Path] = []
    for candidate in candidates:
        if candidate not in unique:
            unique.append(candidate)
    return tuple(unique)


def _resolve_commands_file() -> Path:
    for candidate in _commands_candidates():
        if candidate.is_file():
            return candidate
    return _commands_candidates()[0]


def _load_commands(path: str | Path) -> dict:
    """Load the command catalog without making import-time failure fatal."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = yaml.safe_load(handle) or {}
        if not isinstance(data, dict):
            raise ValueError("commands.yaml must contain a mapping")
        # YAML 1.1 turns the unquoted keys `off:`/`on:` into booleans, which
        # silently disabled «выключись / пора спать» (Phase D finding).
        return {
            ("off" if key is False else "on" if key is True else str(key)): value
            for key, value in data.items()
        }
    except Exception as error:
        logger.error(
            "commands.yaml unavailable at %s (%s: %s)",
            path,
            type(error).__name__,
            str(error)[:160],
        )
        return {}


COMMANDS_FILE = str(_resolve_commands_file())
COMMANDS_FILE_AVAILABLE = Path(COMMANDS_FILE).is_file()
COMMANDS = _load_commands(COMMANDS_FILE)
FILESYSTEM = FileSystemService(
    Path(BASE_DIR), workspace_dir=WORKSPACE_DIR, db_path=STORAGE_PATHS.filesystem_index
)
APPLICATIONS = ApplicationService(Path(BASE_DIR))
SYSTEM_ACTIONS = WindowsActionExecutor()
COMMAND_FEEDBACK = ""


REMINDERS = []


# ---------------------------------------------
# память диалога
# ---------------------------------------------

LAST_CONTEXT = None
LAST_CONTEXT_TIME = 0
CONTEXT_TIMEOUT = 30


# ---------------------------------------------
# режим обучения
# ---------------------------------------------

LEARNING_MODE = False
UNKNOWN_COMMAND = None
PENDING_CONFIRMATION = None
PENDING_CONFIRMATION_AT = 0.0
CONFIRMATION_TIMEOUT = 60.0


# ---------------------------------------------
# действия
# ---------------------------------------------

def open_browser():
    global COMMAND_FEEDBACK
    result = APP_CONTROL.open("chrome")
    if result.status not in {"SUCCESS", "PARTIAL"}:
        try:
            os.startfile("https://google.com")
        except (AttributeError, OSError):
            webbrowser.open("https://google.com")
        window = WINDOW_CONTROL.wait_for_window(
            process_names=("chrome.exe", "msedge.exe", "firefox.exe", "browser.exe", "opera.exe"),
            timeout=6.0,
        )
        if window is None:
            COMMAND_FEEDBACK = "Браузер не открылся."
            return False
        COMMAND_FEEDBACK = f"Браузер открыт: {window.title}."
        return True
    COMMAND_FEEDBACK = result.message
    return True


def open_google():
    webbrowser.open("https://google.com")


def open_youtube():
    webbrowser.open("https://youtube.com")


def open_music():
    global COMMAND_FEEDBACK
    try:
        item = APPLICATIONS.launch("яндекс музыка")
        COMMAND_FEEDBACK = f"Запускаю {item['name']}."
    except FileNotFoundError:
        COMMAND_FEEDBACK = "Приложение Яндекс Музыка не найдено, открываю сайт."
        webbrowser.open("https://music.yandex.ru")


def open_cubase():
    """Launch only the discovered Cubase application, never a shell string."""
    global COMMAND_FEEDBACK
    try:
        item = APPLICATIONS.launch("cubase")
        COMMAND_FEEDBACK = f"Запускаю {item['name']}."
    except FileNotFoundError:
        COMMAND_FEEDBACK = "Cubase не найден среди установленных приложений."


def _runtime_env_value(name: str) -> str:
    """Read a non-secret runtime value without logging its contents."""
    value = str(os.getenv(name, "")).strip()
    if value:
        return value
    env_path = Path(BASE_DIR) / "dev.env"
    try:
        for line in env_path.read_text(encoding="utf-8").splitlines():
            key, separator, item = line.partition("=")
            if separator and key.strip() == name:
                return item.strip().strip('"').strip("'")
    except OSError:
        pass
    return ""


def get_weather_report() -> str:
    """Return current weather for the configured city through OpenWeather."""
    api_key = _runtime_env_value("OPENWEATHER_API_KEY")
    city = _runtime_env_value("WEATHER_CITY") or "Мурино"
    if not api_key:
        return "OpenWeather API не настроен для города Мурино."
    query = urlencode({"q": city, "appid": api_key, "units": "metric", "lang": "ru"})
    request = Request(
        f"https://api.openweathermap.org/data/2.5/weather?{query}",
        headers={"User-Agent": "Jarvis/Phase4"},
    )
    try:
        with urlopen(request, timeout=8) as response:
            payload = json.loads(response.read().decode("utf-8"))
        actual_city = str(payload.get("name") or city).strip()
        main = payload.get("main") or {}
        weather = (payload.get("weather") or [{}])[0]
        temperature = round(float(main["temp"]))
        description = str(weather.get("description") or "условия не указаны").strip()
        return f"Сейчас в городе {actual_city}: {temperature} градусов, {description}."
    except (HTTPError, URLError, TimeoutError, KeyError, TypeError, ValueError, json.JSONDecodeError):
        return f"Не удалось получить погоду для города {city} через OpenWeather."


def open_weather():
    global COMMAND_FEEDBACK
    COMMAND_FEEDBACK = get_weather_report()
    return True


def open_dollar():
    webbrowser.open("https://www.google.com/search?q=курс+доллара")


def open_telegram():
    global COMMAND_FEEDBACK
    result = TELEGRAM.open()
    COMMAND_FEEDBACK = result.message
    return result.status in {"SUCCESS", "PARTIAL"}


def open_discord():
    global COMMAND_FEEDBACK
    COMMAND_FEEDBACK = APP_CONTROL.open("discord").message


def open_steam():
    global COMMAND_FEEDBACK
    COMMAND_FEEDBACK = APP_CONTROL.open("steam").message


def open_settings():
    global COMMAND_FEEDBACK
    result = APP_CONTROL.open_settings()
    COMMAND_FEEDBACK = result.message
    return result.status in {"SUCCESS", "PARTIAL"}


def open_system_settings():
    global COMMAND_FEEDBACK
    result = APP_CONTROL.open_settings()
    COMMAND_FEEDBACK = result.message
    return result.status in {"SUCCESS", "PARTIAL"}


def open_computer():
    """Open the Windows This PC view and verify an Explorer window."""
    global COMMAND_FEEDBACK
    before = {window.hwnd for window in WINDOW_CONTROL.find_windows(("explorer.exe",))}
    try:
        os.startfile("shell:MyComputerFolder")
    except OSError as error:
        COMMAND_FEEDBACK = f"Не удалось открыть Этот компьютер: {error}"
        return False
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        after = WINDOW_CONTROL.find_windows(("explorer.exe",))
        new_windows = [window for window in after if window.hwnd not in before]
        if new_windows:
            COMMAND_FEEDBACK = f"Этот компьютер открыт: {new_windows[0].title}."
            return True
        time.sleep(0.2)
    COMMAND_FEEDBACK = "Окно Проводника не подтвердило открытие «Этот компьютер»."
    return False


def close_explorer():
    """Close Explorer folder windows without terminating the Windows shell."""
    global COMMAND_FEEDBACK
    result = APP_CONTROL.close_explorer()
    COMMAND_FEEDBACK = result.message
    return result.status in {"SUCCESS", "PARTIAL"}


def computer_info():
    global COMMAND_FEEDBACK
    try:
        import psutil
        memory_gb = psutil.virtual_memory().total / (1024 ** 3)
        COMMAND_FEEDBACK = f"Память компьютера: {memory_gb:.1f} гигабайт."
    except Exception:
        COMMAND_FEEDBACK = "Информация о компьютере временно недоступна."
    return True


def open_calculator():
    os.system("start calc.exe")


def open_task_manager():
    global COMMAND_FEEDBACK
    result = APP_CONTROL.open_tool("task_manager")
    COMMAND_FEEDBACK = result.message
    return result.status in {"SUCCESS", "PARTIAL"}


def open_device_manager():
    global COMMAND_FEEDBACK
    result = APP_CONTROL.open_tool("device_manager")
    COMMAND_FEEDBACK = result.message
    return result.status in {"SUCCESS", "PARTIAL"}


def open_disk_management():
    global COMMAND_FEEDBACK
    result = APP_CONTROL.open_tool("disk_management")
    COMMAND_FEEDBACK = result.message
    return result.status in {"SUCCESS", "PARTIAL"}


def open_sound_settings():
    global COMMAND_FEEDBACK
    result = APP_CONTROL.open_settings("ms-settings:sound")
    COMMAND_FEEDBACK = result.message
    return result.status in {"SUCCESS", "PARTIAL"}


def open_bible():
    webbrowser.open("https://www.jw.org/ru/%D0%B1%D0%B8%D0%B1%D0%BB%D0%B8%D1%8F/")


def _target_after_prefix(command: str, prefixes: tuple[str, ...]) -> str:
    value = command.lower().strip()
    for prefix in prefixes:
        if value.startswith(prefix):
            return value[len(prefix):].strip(" ,.!?")
    return value


def open_folder_from_command(command: str) -> bool:
    global COMMAND_FEEDBACK
    target = _target_after_prefix(
        command,
        ("открой папку", "открой каталог", "найди папку", "покажи папку", "перейди в папку", "мне нужна папка", "открой"),
    )
    drive = re.match(
        r"^(?:открой|открыть)\s+(?:локальный\s+)?диск\s*([a-zA-Z])\b(?:\s*,?\s*папк[а-я]*\s+(.+))?$",
        command.lower().strip(),
    )
    path = None
    if drive:
        candidate = Path(f"{drive.group(1).upper()}:\\")
        if drive.group(2):
            candidate = candidate / drive.group(2).strip(" ,.!?")
        if candidate.exists():
            path = candidate
        else:
            COMMAND_FEEDBACK = f"Путь {candidate} не найден."
            return False
    if path is None:
        try:
            matches = FILESYSTEM.find_folder(target)
        except Exception as error:
            COMMAND_FEEDBACK = f"Не удалось найти папку {target}: {error}"
            return False
        if not matches:
            COMMAND_FEEDBACK = f"Папку {target} найти не удалось."
            return False
        if len(matches) > 1:
            options = "; ".join(str(item) for item in matches[:3])
            COMMAND_FEEDBACK = f"Нашёл несколько папок {target}. Уточните вариант: {options}."
            return False
        path = matches[0]
    result = APP_CONTROL.open_path(path)
    COMMAND_FEEDBACK = result.message
    return result.status in {"SUCCESS", "PARTIAL"}


def launch_application_from_command(command: str) -> bool:
    global COMMAND_FEEDBACK
    target = _target_after_prefix(command, ("открой", "запусти", "включи"))
    result = APP_CONTROL.open(target)
    COMMAND_FEEDBACK = result.message
    return result.status in {"SUCCESS", "PARTIAL"}


def close_application_from_command(command: str) -> bool:
    global COMMAND_FEEDBACK
    target = _target_after_prefix(command, ("закрой", "закрыть", "выключи", "останови"))
    if target in {"телеграм", "telegram", "телеграмм"}:
        target = "telegram"
    result = APP_CONTROL.close(target)
    COMMAND_FEEDBACK = result.message
    return result.status in {"SUCCESS", "PARTIAL"}


def show_desktop():
    pyautogui.hotkey("win", "d")


def close_window():
    global COMMAND_FEEDBACK
    active = WINDOW_CONTROL.active_window()
    if active is None:
        COMMAND_FEEDBACK = "Активное окно не найдено."
        return False
    result = WINDOW_CONTROL.close_window(active)
    COMMAND_FEEDBACK = result.message
    return result.status in {"SUCCESS", "PARTIAL"}


def close_browser():
    """Close browser windows with WM_CLOSE and verify the result."""
    global COMMAND_FEEDBACK
    windows = WINDOW_CONTROL.find_windows(("chrome.exe", "msedge.exe", "firefox.exe", "browser.exe", "opera.exe"))
    if not windows:
        COMMAND_FEEDBACK = "Запущенный браузер не найден."
        return False
    statuses = [WINDOW_CONTROL.close_window(window) for window in windows]
    if all(status.status == "SUCCESS" for status in statuses):
        COMMAND_FEEDBACK = "Браузер закрыт."
        return True
    COMMAND_FEEDBACK = "Не все окна браузера закрылись; часть приложения может работать в фоне."
    return False


def make_screenshot():

    screenshot = pyautogui.screenshot()

    filename = f"screenshot_{datetime.datetime.now().strftime('%H_%M_%S')}.png"

    screenshot.save(filename)

    print("Скриншот сохранен:", filename)


def shutdown_pc():
    SYSTEM_ACTIONS.execute_power("shutdown", confirmed=True)


def reboot_pc():
    SYSTEM_ACTIONS.execute_power("reboot", confirmed=True)


def set_system_mute(muted):
    """Mute/unmute the current Windows output endpoint."""
    from pycaw.pycaw import AudioUtilities

    device = AudioUtilities.GetSpeakers()
    endpoint = getattr(device, "EndpointVolume", None)
    if endpoint is None:
        # Older pycaw releases expose Activate() on the device wrapper.
        from ctypes import POINTER, cast
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import IAudioEndpointVolume
        interface = device.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        endpoint = cast(interface, POINTER(IAudioEndpointVolume))
    endpoint.SetMute(1 if muted else 0, None)


def run_custom_command(script_name):
    """Run a bundled command script when the matching .exe/.ahk exists."""
    root = Path(BASE_DIR) / "voice_engine" / "custom-commands"
    for suffix in (".exe", ".ahk"):
        path = root / f"{script_name}{suffix}"
        if path.is_file():
            if suffix == ".exe":
                subprocess.Popen([str(path)])
            else:
                os.startfile(str(path))
            return
    raise FileNotFoundError(f"Командный скрипт не найден: {script_name}")


# ---------------------------------------------
# intent → действие
# ---------------------------------------------

ACTIONS = {

    "open_browser": open_browser,
    "open_google": open_google,
    "open_youtube": open_youtube,
    "music": open_music,
    "open_music_service": open_music,
    "open_cubase": open_cubase,

    "open_telegram": open_telegram,
    "open_discord": open_discord,
    "open_steam": open_steam,
    "open_bible": open_bible,
    "open_system_settings": open_system_settings,
    "open_sound_settings": open_sound_settings,
    "open_computer": open_computer,
    "close_explorer": close_explorer,
    "computer_info": computer_info,
    "open_productivity": open_calculator,

    "weather": open_weather,
    "currency_dollar": open_dollar,

    "show_desktop": show_desktop,
    "close_window": close_window,
    "close_browser": close_browser,
    "screenshot": make_screenshot,

    "shutdown": shutdown_pc,
    "reboot": reboot_pc,
    "sound_on": lambda: set_system_mute(False),
    "sound_off": lambda: set_system_mute(True),
    "music_next": lambda: run_custom_command("Next music"),
    "music_prev": lambda: run_custom_command("Prev music"),
    "music_off": lambda: run_custom_command("Stop music"),
    "music_save": lambda: run_custom_command("Save music"),
    "gaming_mode_on": lambda: run_custom_command("Switch to gaming mode"),
    "gaming_mode_off": lambda: run_custom_command("Switch back to workspace"),
    "switch_to_headphones": lambda: run_custom_command("Switch to headphones"),
    "switch_to_dynamics": lambda: run_custom_command("Switch to dynamics"),
}


# ---------------------------------------------
# обучение новой команды
# ---------------------------------------------

def learn_command(command, intent):

    if intent not in COMMANDS:
        print("Неизвестный intent:", intent)
        return

    if command not in COMMANDS[intent]:

        COMMANDS[intent].append(command)

        with open(COMMANDS_FILE, "w", encoding="utf-8") as f:
            yaml.dump(COMMANDS, f, allow_unicode=True)

        print("Jarvis выучил новую команду:", command)


# ---------------------------------------------
# поиск интента
# ---------------------------------------------

def find_intent(command):
    normalized = " ".join(str(command or "").lower().replace("ё", "е").split())
    normalized = re.sub(r"^(?:джарвис|jarvis|обвес)[,.!?;:\s]+", "", normalized).strip()
    if not normalized:
        return None
    command_tokens = set(normalized.split())
    best_score = 0
    best_intent = None

    # Exact phrases are authoritative.  This also prevents a fuzzy generic
    # intent from winning over a more specific command.
    for intent, phrases in COMMANDS.items():
        for phrase in phrases:
            if normalized == " ".join(str(phrase).lower().replace("ё", "е").split()):
                return intent

    starts_like_command = bool(
        re.match(
            r"^(?:пожалуйста\s+)?(?:открой|открывай|закрой|закрывай|запусти|запускай|"
            r"включи|включай|выключи|выключай|покажи|найди|сделай|поставь|"
            r"переключи|верни|убери|останови|сохрани|добавь|лайкни|перезагрузи)\b",
            normalized,
        )
    )

    for intent, phrases in COMMANDS.items():
        for phrase in phrases:
            phrase_normalized = " ".join(str(phrase).lower().replace("ё", "е").split())
            phrase_tokens = set(phrase_normalized.split())
            if not phrase_tokens:
                continue

            # Keep natural variants such as "открой браузер пожалуйста", but
            # do not route a conversation to a command merely because it
            # shares one generic word like "сегодня".
            contains_phrase = starts_like_command and (
                normalized.startswith(phrase_normalized + " ")
                or phrase_normalized in normalized
            )
            overlap = len(command_tokens & phrase_tokens) / len(phrase_tokens)
            score = fuzz.token_set_ratio(normalized, phrase_normalized)
            accepted = contains_phrase or (
                starts_like_command and overlap >= 0.75 and score >= 78
            )
            if accepted and score > best_score:
                best_score = score
                best_intent = intent

    return best_intent


# ---------------------------------------------
# контекстные команды
# ---------------------------------------------

def context_command(command):

    global LAST_CONTEXT

    if LAST_CONTEXT == "music":

        if "следующий" in command or "дальше" in command:
            os.system("Next_music.exe")
            return True

        if "предыдущий" in command:
            os.system("Prev_music.exe")
            return True

        if "стоп" in command:
            os.system("Stop_music.exe")
            return True

    return False


# ---------------------------------------------
# основной запуск команды
# ---------------------------------------------

def run_command(command):

    global LAST_CONTEXT
    global LAST_CONTEXT_TIME
    global LEARNING_MODE
    global UNKNOWN_COMMAND
    global COMMAND_FEEDBACK
    global PENDING_CONFIRMATION
    global PENDING_CONFIRMATION_AT

    command = command.lower()
    COMMAND_FEEDBACK = ""

    if PENDING_CONFIRMATION:
        if time.time() - PENDING_CONFIRMATION_AT > CONFIRMATION_TIMEOUT:
            PENDING_CONFIRMATION = None
            PENDING_CONFIRMATION_AT = 0.0
            COMMAND_FEEDBACK = "Время подтверждения истекло. Команда не выполнена."
            return True
        if command.strip() in {"да", "подтверждаю", "подтвердить", "выполняй"}:
            intent = PENDING_CONFIRMATION
            PENDING_CONFIRMATION = None
            PENDING_CONFIRMATION_AT = 0.0
            action = ACTIONS.get(intent)
            if action:
                action()
                COMMAND_FEEDBACK = "Подтверждение получено. Команда выполнена."
                return True
        if command.strip() in {"нет", "отмена", "отменить", "не надо"}:
            PENDING_CONFIRMATION = None
            PENDING_CONFIRMATION_AT = 0.0
            COMMAND_FEEDBACK = "Команда отменена."
            return True
        COMMAND_FEEDBACK = "Ожидаю подтверждение: скажите «да» или «нет»."
        return True


    # -----------------------------------------
    # режим обучения
    # -----------------------------------------

    if LEARNING_MODE:

        intent = command.strip()

        learn_command(UNKNOWN_COMMAND, intent)

        LEARNING_MODE = False
        UNKNOWN_COMMAND = None

        return True


    # -----------------------------------------
    # сброс контекста
    # -----------------------------------------

    if time.time() - LAST_CONTEXT_TIME > CONTEXT_TIMEOUT:
        LAST_CONTEXT = None

    # Local file/application actions are resolved before Ollama. Existing
    # exact command intents keep their established handlers.
    known_intent = find_intent(command)
    if any(command.startswith(prefix) for prefix in ("открой папку", "открой каталог", "найди папку", "покажи папку", "перейди в папку", "мне нужна папка")):
        return open_folder_from_command(command)
    if known_intent is None and any(command.startswith(prefix) for prefix in ("открой ", "запусти ", "включи ")):
        if APPLICATIONS.find(command) or any(alias in command for aliases in APP_ALIASES.values() for alias in aliases):
            return launch_application_from_command(command)


    # -----------------------------------------
    # google поиск
    # -----------------------------------------

    if "найди" in command:

        query = command.replace("найди", "").strip()

        if query:

            webbrowser.open(
                f"https://www.google.com/search?q={query}"
            )

        return True


    # -----------------------------------------
    # напоминание
    # -----------------------------------------

    if "напомни" in command:

        numbers = re.findall(r"\d+", command)

        if numbers:

            minutes = int(numbers[0])

            remind_time = time.time() + minutes * 60

            REMINDERS.append(remind_time)

            print(f"Напоминание через {minutes} минут")

        return True


    # -----------------------------------------
    # поиск интента
    # -----------------------------------------

    intent = known_intent or find_intent(command)

    if intent in {"shutdown", "reboot"}:
        PENDING_CONFIRMATION = intent
        PENDING_CONFIRMATION_AT = time.time()
        COMMAND_FEEDBACK = "Это прерывающая системная команда. Подтвердите выполнение словами «да» или «нет»."
        return True


    # -----------------------------------------
    # если команда неизвестна
    # -----------------------------------------

    if not intent:

        if context_command(command):
            return True

        print("Jarvis: не знаю такую команду")

        LEARNING_MODE = True
        UNKNOWN_COMMAND = command

        print("Скажи intent команды")

        return True


    print("INTENT:", intent)


    action = ACTIONS.get(intent)

    if action:

        action()

        LAST_CONTEXT = intent
        LAST_CONTEXT_TIME = time.time()

        return True


    return False


def get_last_command_feedback() -> str:
    return COMMAND_FEEDBACK


def has_pending_confirmation() -> bool:
    global PENDING_CONFIRMATION, PENDING_CONFIRMATION_AT
    if not PENDING_CONFIRMATION:
        return False
    if time.time() - PENDING_CONFIRMATION_AT > CONFIRMATION_TIMEOUT:
        PENDING_CONFIRMATION = None
        PENDING_CONFIRMATION_AT = 0.0
        return False
    return True
