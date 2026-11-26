"""Desktop application and browser commands shared by text chat and voice.

One deterministic parser turns a Russian phrase into a fixed, named action;
the executor performs it through the verified Windows window layer
(``WindowControlService``/``ApplicationControlService``).  No free-form shell
command is built from user text, and every result reports what really
happened (SUCCESS / PARTIAL / FAILED) instead of an optimistic "done".

Supported actions
-----------------
open / close / focus (найти, переключиться) / minimize / maximize /
fullscreen / windowed / type (написать текст в приложение) / screenshot /
browser: open_site, web_search, new_tab, close_tab, reload, back, forward.
"""

from __future__ import annotations

import os
import re
import subprocess
import time
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote_plus

from services.window_control_service import PROCESS_ALIASES, WINDOW_CONTROL, WindowInfo

try:  # pragma: no cover - optional on non-Windows CI
    import win32con
    import win32gui
except Exception:  # pragma: no cover
    win32con = win32gui = None


DONE_PHRASE = "Выполнено, сэр."

# Jarvis PRO features (see services/edition_service.py).  Opening/closing the
# browser application itself stays in Lite; browser navigation and typing
# dictated text into another window are PRO.
_EDITION_LOCKED_ACTIONS = {
    "open_site": "browser", "web_search": "browser", "new_tab": "browser",
    "close_tab": "browser", "reload": "browser", "back": "browser",
    "forward": "browser", "type": "dictation",
}

BROWSER_PROCESSES = PROCESS_ALIASES["browser"]

# Russian/English spoken names -> PROCESS_ALIASES key or executable name.
SPOKEN_APP_ALIASES: dict[str, tuple[str, ...]] = {
    "telegram": ("телеграм", "телеграмм", "телега", "telegram"),
    "chrome": ("хром", "гугл хром", "chrome"),
    "edge": ("эдж", "edge", "майкрософт эдж"),
    "browser": ("браузер", "browser"),
    "explorer": ("проводник", "explorer", "мой компьютер", "этот компьютер", "компьютер"),
    "settings": ("настройки windows", "параметры windows", "параметры"),
    "notepad": ("блокнот", "notepad"),
    "calculator": ("калькулятор", "calculator"),
    "task_manager": ("диспетчер задач",),
    "discord": ("дискорд", "discord"),
    "steam": ("стим", "steam"),
    "spotify": ("спотифай", "spotify"),
    "word": ("ворд", "word"),
    "excel": ("эксель", "excel"),
    "figma": ("фигма", "figma"),
    "vscode": ("vs code", "вс код", "visual studio code"),
    "obs": ("обс", "obs"),
    "cubase": ("кубейс", "cubase"),
    "photoshop": ("фотошоп", "photoshop"),
}

EXTRA_PROCESSES: dict[str, tuple[str, ...]] = {
    "discord": ("discord.exe",),
    "steam": ("steam.exe", "steamwebhelper.exe"),
    "spotify": ("spotify.exe",),
    "word": ("winword.exe",),
    "excel": ("excel.exe",),
    "figma": ("figma.exe",),
    "vscode": ("code.exe",),
    "obs": ("obs64.exe", "obs32.exe"),
    "cubase": ("cubase13.exe", "cubase12.exe", "cubase.exe"),
    "photoshop": ("photoshop.exe",),
}


@dataclass(frozen=True)
class AppCommand:
    action: str
    target: str = ""
    text: str = ""


@dataclass
class AppCommandResult:
    status: str  # SUCCESS / PARTIAL / FAILED
    message: str
    path: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.status in {"SUCCESS", "PARTIAL"}


def _normalize(text: str) -> str:
    value = " ".join(str(text or "").lower().replace("ё", "е").split())
    value = re.sub(r"^(?:джарвис|jarvis)[,.!?;:\s]+", "", value)
    value = re.sub(r"^пожалуйста[,\s]+", "", value)
    value = re.sub(r"[,\s]+пожалуйста$", "", value)
    return value.strip(" .!?;")


def _clean_target(value: str) -> str:
    value = str(value or "").strip(" ,.!?;:«»\"'")
    value = re.sub(r"^(?:окно|приложение|программу|программа|приложения|окна)\s+", "", value)
    return value.strip(" ,.!?;:«»\"'")


ACTIVE_WINDOW_WORDS = {"", "окно", "это окно", "текущее окно", "активное окно", "его", "ее", "это"}


class AppCommandService:
    """Parse and execute desktop commands with verified results."""

    def __init__(self, windows=None, app_control=None, text_input=None, hotkey=None, screenshot_dir: Path | None = None):
        self.windows = windows or WINDOW_CONTROL
        self._app_control = app_control
        self._text_input = text_input
        self._hotkey = hotkey
        self._screenshot_dir = screenshot_dir

    # ------------------------------------------------------------------
    # lazy collaborators (keep import of heavy modules off the parse path)
    # ------------------------------------------------------------------

    @property
    def app_control(self):
        if self._app_control is None:
            from services.app_control_service import APP_CONTROL

            self._app_control = APP_CONTROL
        return self._app_control

    @property
    def text_input(self):
        if self._text_input is None:
            from services.text_input_service import TEXT_INPUT

            self._text_input = TEXT_INPUT
        return self._text_input

    def hotkey(self, *keys: str) -> None:
        if self._hotkey is not None:
            self._hotkey(*keys)
            return
        import pyautogui

        pyautogui.hotkey(*keys)

    @property
    def screenshot_dir(self) -> Path:
        if self._screenshot_dir is not None:
            return Path(self._screenshot_dir)
        pictures = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Pictures"
        return pictures / "Jarvis Screenshots"

    # ------------------------------------------------------------------
    # parsing
    # ------------------------------------------------------------------

    def parse(self, text: str) -> AppCommand | None:
        g = _normalize(text)
        if not g:
            return None

        # Screenshot ------------------------------------------------------
        if re.fullmatch(
            r"(?:сделай|сними|делай|создай)?\s*(?:скрин|скриншот|снимок экрана|screenshot)"
            r"(?:\s+(?:экрана|рабочего стола))?|заскринь(?:\s+экран)?",
            g,
        ):
            return AppCommand("screenshot")

        # Browser tabs/navigation ----------------------------------------
        browser_actions = {
            r"(?:открой\s+)?нов(?:ую|ая)\s+вкладк[уа]": "new_tab",
            r"закрой\s+(?:эту\s+|текущую\s+)?вкладку": "close_tab",
            r"(?:обнови|перезагрузи)\s+(?:страницу|вкладку)": "reload",
            r"(?:вернись\s+)?назад\s+в\s+браузере|браузер\s+назад": "back",
            r"браузер\s+вперед|вперед\s+в\s+браузере": "forward",
        }
        for pattern, action in browser_actions.items():
            if re.fullmatch(pattern, g):
                return AppCommand(action)

        match = re.fullmatch(
            r"(?:найди|поищи|загугли|погугли)\s+(?:в\s+(?:интернете|гугле|google|браузере|сети)\s+)?(.+)",
            g,
        )
        if match and re.match(r"^(?:загугли|погугли)", g) or (
            match and re.search(r"\bв\s+(?:интернете|гугле|google|браузере|сети)\b", g)
        ):
            query = re.sub(r"^в\s+(?:интернете|гугле|google|браузере|сети)\s+", "", match.group(1)).strip()
            if query:
                return AppCommand("web_search", text=query)

        match = re.fullmatch(r"(?:открой|зайди\s+на|перейди\s+на)\s+(?:сайт\s+)?((?:https?://)?[a-z0-9.-]+\.[a-z]{2,}(?:/\S*)?)", g)
        if match:
            return AppCommand("open_site", target=match.group(1))

        # Map routes: Google Maps / Yandex Maps / 2GIS ---------------------
        route = self._parse_route(g)
        if route is not None:
            return route

        # Typing into an application ------------------------------------
        match = re.fullmatch(r"(?:напиши|напечатай|введи)\s+в\s+([^:]+?)\s*[:,]\s*(.+)", text.strip(), re.IGNORECASE)
        if match is None:
            match = re.fullmatch(
                r"(?:джарвис[,\s]+)?(?:напиши|напечатай|введи)\s+в\s+(блокнот\w*|ворд\w*|телеграм\w*|окн\w+|поле\w*)\s+(.+)",
                text.strip(),
                re.IGNORECASE,
            )
        if match:
            target = _clean_target(match.group(1).lower().replace("ё", "е"))
            body = match.group(2).strip()
            if target in {"поле", "поле ввода", "окно", "активное окно", "это окно"}:
                target = ""
            return AppCommand("type", target=target, text=body)
        match = re.fullmatch(r"(?:джарвис[,\s]+)?(?:напечатай|введи текст)\s*[:,]?\s+(.+)", text.strip(), re.IGNORECASE)
        if match:
            return AppCommand("type", target="", text=match.group(1).strip())

        # «Закрой компьютер» = close the «Этот компьютер» (Explorer) window,
        # never a shutdown (owner report 2026-11-26).  Shutdown stays with
        # explicit «выключи компьютер / заверши работу» and its confirmation.
        if re.fullmatch(r"(?:закрой|закрыть|закрывай)\s+(?:мой\s+|этот\s+)?(?:компьютер|проводник)", g):
            return AppCommand("close", target="мой компьютер")
        # Window state ----------------------------------------------------
        if re.fullmatch(r"сверни\s+(?:все|всё)(?:\s+окна)?", g):
            return AppCommand("minimize_all")
        match = re.fullmatch(r"(?:переведи|сделай|включи|открой|разверни)?\s*(.*?)\s*(?:в\s+)?(?:полноэкранн\w+\s+режим\w*|на\s+(?:весь|полный)\s+экран|во\s+весь\s+экран)", g)
        if match and (
            re.search(r"полноэкранн|весь экран|полный экран", g)
        ):
            target = _clean_target(match.group(1))
            if target in {"режим", "полноэкранный"}:
                target = ""
            return AppCommand("fullscreen", target=target)
        match = re.fullmatch(r"(?:переведи|сделай|включи|верни)?\s*(.*?)\s*(?:в\s+)?оконн\w+\s+режим\w*", g)
        if match:
            return AppCommand("windowed", target=_clean_target(match.group(1)))
        match = re.fullmatch(r"(?:восстанови|верни)\s+(?:окно\s+)?(.+)", g)
        if match and not re.search(r"звук|громкост|чат|сообщени|настройк", g):
            return AppCommand("windowed", target=_clean_target(match.group(1)))
        match = re.fullmatch(r"(?:сверни|минимизируй|спрячь|скрой)\s*(.*)", g)
        if match:
            return AppCommand("minimize", target=_clean_target(match.group(1)))
        # «Убери окно / убери браузер» = minimize; «убери» alone is too broad.
        match = re.fullmatch(r"убери\s+(?:с\s+экрана\s+)?((?:окно|окна|браузер|проводник|мой компьютер)(?:\s+.*)?)", g)
        if match:
            return AppCommand("minimize", target=_clean_target(match.group(1)))
        match = re.fullmatch(r"(?:разверни|максимизируй)\s*(.*)", g)
        if match:
            return AppCommand("maximize", target=_clean_target(match.group(1)))

        # Find / focus ----------------------------------------------------
        match = re.fullmatch(
            r"(?:переключись\s+на|перейди\s+(?:в|на)|покажи|найди|активируй)\s+(?:окно|приложение)\s+(.+)"
            r"|(?:переключись\s+на|переключи\s+на)\s+(.+)",
            g,
        )
        if match:
            target = _clean_target(match.group(1) or match.group(2))
            if target:
                return AppCommand("focus", target=target)
        return None

    # ------------------------------------------------------------------
    # window resolution
    # ------------------------------------------------------------------

    def _alias_key(self, target: str) -> str:
        normalized = target.lower().strip()
        for key, aliases in SPOKEN_APP_ALIASES.items():
            if normalized == key or any(normalized == alias or alias in normalized for alias in aliases):
                return key
        return ""

    def resolve_windows(self, target: str) -> list[WindowInfo]:
        """Find top-level windows for a spoken app name (RU/EN)."""
        target = _clean_target(target)
        if target in ACTIVE_WINDOW_WORDS:
            # «Сверни окно» said to Jarvis means the window the user was
            # working in, not Jarvis itself: the topmost other window.
            return self._user_windows(self.windows.list_windows())[:1]
        key = self._alias_key(target)
        processes = PROCESS_ALIASES.get(key, ()) + EXTRA_PROCESSES.get(key, ())
        windows: list[WindowInfo] = []
        if processes:
            windows = self.windows.find_windows(processes)
            if not windows:
                windows = self.windows.find_windows(processes, visible_only=False)
        if not windows:
            windows = self.windows.find_for_query(key or target)
        if not windows:
            windows = self.windows.find_for_query(target, visible_only=False)
        if not windows:
            windows = self.windows.find_windows(title_contains=(target,), visible_only=False)
        return self._user_windows(windows)

    # Shell windows that are not user windows (desktop, taskbar).
    SHELL_TITLES = {"program manager", "start", "пуск"}
    JARVIS_PROCESSES = {"python.exe", "pythonw.exe", "jarvisassistant.exe", "jarvisbackend.exe", "jarvis.exe"}

    def _user_windows(self, windows) -> list:
        """User windows only, most useful first: no Jarvis, no desktop shell,
        open (not minimized) windows before minimized ones.  Jarvis is told
        apart by its process, so a browser tab titled «Jarvis …» still counts.
        """
        own_pid = os.getpid()
        result = []
        for window in windows or []:
            title = str(window.title or "").strip()
            if window.pid == own_pid or not title or title.lower() in self.SHELL_TITLES:
                continue
            if str(window.process_name or "").lower() in self.JARVIS_PROCESSES and "jarvis" in title.lower():
                continue
            if not getattr(window, "visible", True):
                continue
            result.append(window)
        return sorted(result, key=lambda window: bool(getattr(window, "minimized", False)))

    def _show(self, window: WindowInfo, command: int) -> None:
        if win32gui is None:
            raise RuntimeError("Windows API недоступен")
        win32gui.ShowWindow(window.hwnd, command)

    # ------------------------------------------------------------------
    # execution
    # ------------------------------------------------------------------

    def execute(self, command: AppCommand) -> AppCommandResult:
        handler = getattr(self, f"_do_{command.action}", None)
        if handler is None:
            return AppCommandResult("FAILED", "Эта команда пока не поддерживается.")
        locked = _EDITION_LOCKED_ACTIONS.get(command.action)
        if locked:
            from services.edition_service import feature_allowed, pro_message

            if not feature_allowed(locked):
                return AppCommandResult("FAILED", pro_message(locked))
        try:
            return handler(command)
        except Exception as error:
            return AppCommandResult("FAILED", f"Команда не выполнена: {type(error).__name__}.")

    def handle(self, text: str) -> AppCommandResult | None:
        command = self.parse(text)
        return None if command is None else self.execute(command)

    def _window_or_fail(self, target: str) -> tuple[WindowInfo | None, AppCommandResult | None]:
        windows = self.resolve_windows(target)
        if not windows:
            name = target or "активное окно"
            return None, AppCommandResult("FAILED", f"Окно «{name}» не найдено. Возможно, приложение не запущено.")
        return windows[0], None

    def _do_open(self, command: AppCommand) -> AppCommandResult:
        result = self.app_control.open(command.target)
        return AppCommandResult(result.status if result.status in {"SUCCESS", "PARTIAL"} else "FAILED", result.message)

    def _do_close(self, command: AppCommand) -> AppCommandResult:
        window, failure = self._window_or_fail(command.target)
        if failure:
            return failure
        result = self.windows.close_window(window)
        return AppCommandResult(result.status if result.status in {"SUCCESS", "PARTIAL"} else "FAILED", result.message)

    def _do_focus(self, command: AppCommand) -> AppCommandResult:
        window, failure = self._window_or_fail(command.target)
        if failure:
            return failure
        result = self.windows.activate(window)
        if result.status == "SUCCESS":
            return AppCommandResult("SUCCESS", f"Нашёл и открыл окно «{window.title}».")
        return AppCommandResult("PARTIAL" if result.status == "PARTIAL" else "FAILED", result.message)

    def _do_minimize(self, command: AppCommand) -> AppCommandResult:
        window, failure = self._window_or_fail(command.target)
        if failure:
            return failure
        self._show(window, win32con.SW_MINIMIZE)
        time.sleep(0.2)
        if win32gui.IsIconic(window.hwnd):
            return AppCommandResult("SUCCESS", f"Окно «{window.title}» свёрнуто.")
        return AppCommandResult("FAILED", f"Окно «{window.title}» не свернулось.")

    def _do_minimize_all(self, command: AppCommand) -> AppCommandResult:
        self.hotkey("win", "m")
        return AppCommandResult("SUCCESS", "Все окна свёрнуты.")

    def _do_maximize(self, command: AppCommand) -> AppCommandResult:
        window, failure = self._window_or_fail(command.target)
        if failure:
            return failure
        # Activate first: activation restores a minimized window, which would
        # otherwise undo the maximize.
        self.windows.activate(window)
        self._show(window, win32con.SW_MAXIMIZE)
        time.sleep(0.2)
        placement = win32gui.GetWindowPlacement(window.hwnd)
        if placement and placement[1] == win32con.SW_SHOWMAXIMIZED:
            return AppCommandResult("SUCCESS", f"Окно «{window.title}» развёрнуто.")
        return AppCommandResult("PARTIAL", f"Окно «{window.title}» получило команду развернуться.")

    def _is_browser(self, window: WindowInfo) -> bool:
        return window.process_name in BROWSER_PROCESSES

    def _do_fullscreen(self, command: AppCommand) -> AppCommandResult:
        window, failure = self._window_or_fail(command.target)
        if failure:
            return failure
        if window.minimized:
            self._show(window, win32con.SW_RESTORE)
        self.windows.activate(window)
        if self._is_browser(window):
            # Browsers have a real fullscreen mode; F11 toggles it.
            self.hotkey("f11")
            return AppCommandResult("SUCCESS", f"«{window.title}» переведён в полноэкранный режим.")
        self._show(window, win32con.SW_MAXIMIZE)
        return AppCommandResult("SUCCESS", f"Окно «{window.title}» развёрнуто на весь экран.")

    def _do_windowed(self, command: AppCommand) -> AppCommandResult:
        window, failure = self._window_or_fail(command.target)
        if failure:
            return failure
        self.windows.activate(window)
        if self._is_browser(window) and self._covers_monitor(window) and not self._is_maximized(window):
            self.hotkey("f11")  # leave browser fullscreen
        self._show(window, win32con.SW_RESTORE)
        return AppCommandResult("SUCCESS", f"Окно «{window.title}» переведено в оконный режим.")

    def _is_maximized(self, window: WindowInfo) -> bool:
        try:
            return win32gui.GetWindowPlacement(window.hwnd)[1] == win32con.SW_SHOWMAXIMIZED
        except Exception:
            return False

    @staticmethod
    def _covers_monitor(window: WindowInfo) -> bool:
        try:
            import win32api

            monitor = win32api.MonitorFromWindow(window.hwnd)
            left, top, right, bottom = win32api.GetMonitorInfo(monitor)["Monitor"]
            w_left, w_top, w_right, w_bottom = window.rect
            return w_left <= left and w_top <= top and w_right >= right and w_bottom >= bottom
        except Exception:
            return False

    def _do_type(self, command: AppCommand) -> AppCommandResult:
        if not command.text.strip():
            return AppCommandResult("FAILED", "Не понял, какой текст написать.")
        if command.target:
            window, failure = self._window_or_fail(command.target)
            if failure:
                opened = self.app_control.open(command.target)
                if opened.status not in {"SUCCESS", "PARTIAL"}:
                    return failure
                time.sleep(0.6)
            else:
                activated = self.windows.activate(window)
                if activated.status == "FAILED":
                    return AppCommandResult("FAILED", activated.message)
                time.sleep(0.25)
        result = self.text_input.insert(command.text)
        status = result.status if result.status in {"SUCCESS", "PARTIAL"} else "FAILED"
        # Typing never presses Enter: nothing is sent on the user's behalf.
        return AppCommandResult(status, result.message + (" Отправку не выполнял." if status != "FAILED" else ""))

    def _do_screenshot(self, command: AppCommand) -> AppCommandResult:
        import pyautogui

        directory = self.screenshot_dir
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"screenshot_{time.strftime('%Y%m%d_%H%M%S')}.png"
        suffix = 1
        while path.exists():
            path = directory / f"screenshot_{time.strftime('%Y%m%d_%H%M%S')}_{suffix}.png"
            suffix += 1
        pyautogui.screenshot().save(path)
        if not path.is_file() or path.stat().st_size == 0:
            return AppCommandResult("FAILED", "Скриншот не сохранился.")
        self.reveal_in_explorer(path)
        return AppCommandResult("SUCCESS", DONE_PHRASE, path=str(path))

    @staticmethod
    def reveal_in_explorer(path: Path) -> None:
        """Open the folder in Explorer with the file selected."""
        try:
            subprocess.Popen(["explorer", f"/select,{Path(path)}"])
        except OSError:
            os.startfile(str(Path(path).parent))

    # browser ---------------------------------------------------------------

    def _do_open_site(self, command: AppCommand) -> AppCommandResult:
        url = command.target if command.target.startswith("http") else f"https://{command.target}"
        if not webbrowser.open(url, new=2):
            return AppCommandResult("FAILED", f"Не удалось открыть {url}.")
        return AppCommandResult("SUCCESS", f"Открываю {url} в браузере.")

    # maps -------------------------------------------------------------------

    MAP_SERVICES = {
        "yandex": ("яндекс карт", "яндекс навигатор", "яндекс"),
        "2gis": ("2гис", "2 гис", "два гис", "дубльгис", "2gis"),
        "google": ("гугл карт", "google карт", "google maps", "гугл мапс", "гугл"),
    }

    @classmethod
    def _parse_route(cls, g: str) -> AppCommand | None:
        match = re.fullmatch(
            r"(?:построй|проложи|покажи|открой)\s+(?:мне\s+)?(?:маршрут|дорогу|путь)\s+"
            r"(?:от\s+(?P<origin>.+?)\s+)?(?:до|в|к|на)\s+(?P<dest>.+?)"
            r"(?:\s+(?:на|в|через)\s+(?P<service>яндекс\w*(?:\s+карт\w*|\s+навигатор\w*)?|2\s?гис\w*|два\s+гис\w*|дубльгис\w*|2gis|гугл\w*(?:\s+карт\w*|\s+мапс)?|google(?:\s+\w+)?))?",
            g,
        ) or re.fullmatch(
            r"как\s+(?:мне\s+)?(?:доехать|добраться|дойти|проехать)\s+(?:от\s+(?P<origin>.+?)\s+)?(?:до|в|к|на)\s+(?P<dest>.+?)"
            r"(?:\s+(?:на|в|через)\s+(?P<service>яндекс\w*(?:\s+карт\w*)?|2\s?гис\w*|гугл\w*(?:\s+карт\w*)?|google(?:\s+\w+)?))?",
            g,
        )
        if not match:
            return None
        destination = match.group("dest").strip(" ,.")
        if not destination or any(word in destination for words in cls.MAP_SERVICES.values() for word in words):
            # "построй маршрут в гугл картах" names the service, not a destination;
            # maps_service asks "Куда строим маршрут?" for that case.
            return None
        service = "yandex"
        spoken = (match.group("service") or "").strip()
        for key, words in cls.MAP_SERVICES.items():
            if spoken and any(word in spoken for word in words):
                service = key
                break
        return AppCommand("route", target=service, text=destination + "|" + (match.group("origin") or "").strip(" ,."))

    SERVICE_NAMES = {"google": "Google Картах", "2gis": "2ГИС", "yandex": "Яндекс Картах"}

    def _do_route(self, command: AppCommand) -> AppCommandResult:
        """Resolve places (slang -> real place, near the user) and open a real route."""
        from services.geo_service import plan_route, route_url

        destination, _, origin = command.text.partition("|")
        plan = plan_route(destination, origin)
        if plan.status == "not_found":
            return AppCommandResult("FAILED", f"Не нашёл на карте «{destination}», сэр. Скажите точнее, например улицу или станцию метро.")
        target = plan.destination or plan.options[0]
        url = route_url(command.target, plan.origin, target)
        if not webbrowser.open(url, new=2):
            return AppCommandResult("FAILED", "Не удалось открыть карту.")
        place = target.name.split(",")[0]
        text = f"Строю маршрут до «{place}» в {self.SERVICE_NAMES.get(command.target, 'Яндекс Картах')}."
        if plan.origin is None:
            text += " Откуда — не знаю: укажите домашний адрес в настройках, и маршрут будет строиться сразу."
        if plan.status == "choose":
            others = ", ".join(p.name.split(",")[0] for p in plan.options[1:])
            text += f" Есть и другие варианты: {others}."
        return AppCommandResult("SUCCESS", text, extra={"url": url})

    def _do_web_search(self, command: AppCommand) -> AppCommandResult:
        url = f"https://www.google.com/search?q={quote_plus(command.text)}"
        if not webbrowser.open(url, new=2):
            return AppCommandResult("FAILED", "Не удалось открыть браузер для поиска.")
        return AppCommandResult("SUCCESS", f"Ищу в интернете: {command.text}.")

    def _browser_hotkey(self, keys: tuple[str, ...], done: str) -> AppCommandResult:
        windows = self.windows.find_windows(BROWSER_PROCESSES)
        if not windows:
            return AppCommandResult("FAILED", "Открытый браузер не найден.")
        activated = self.windows.activate(windows[0])
        if activated.status == "FAILED":
            return AppCommandResult("FAILED", activated.message)
        self.hotkey(*keys)
        return AppCommandResult("SUCCESS", done)

    def _do_new_tab(self, command):
        return self._browser_hotkey(("ctrl", "t"), "Открыл новую вкладку.")

    def _do_close_tab(self, command):
        return self._browser_hotkey(("ctrl", "w"), "Вкладка закрыта.")

    def _do_reload(self, command):
        return self._browser_hotkey(("f5",), "Страница обновлена.")

    def _do_back(self, command):
        return self._browser_hotkey(("alt", "left"), "Вернулся назад.")

    def _do_forward(self, command):
        return self._browser_hotkey(("alt", "right"), "Перешёл вперёд.")


APP_COMMANDS = AppCommandService()


# ---------------------------------------------------------------------------
# Dispatcher contract: app.open / folder.open with a "name" slot.
# Closing apps is deliberately not here (confirmation flow of the dispatcher).
# ---------------------------------------------------------------------------

OPEN_TRIGGER_PHRASES = ("открой ...", "запусти ...", "открой папку ...", "открой", "запусти", "открой папку")

_OPEN_FOLDER = re.compile(r"(?:открой|покажи|перейди\s+в)\s+(?:папку|каталог|директорию)(?:\s+(?P<name>.+))?")
_OPEN_APP = re.compile(r"(?:открой|запусти|включи)(?:\s+(?:приложение|программу))?(?:\s+(?P<name>.+))?")
_NOT_AN_APP = ("сайт", "маршрут", "дорогу", "путь", "заметк", "записк", "вкладк", "файл", "диск ")


class OpenService:
    """Open an application or a folder; ask «Что открыть, сэр?» when the name is missing."""

    def parse(self, text: str, *, channel: str = "voice"):
        from services.command_contract import CommandMatch

        g = _normalize(text)
        match = _OPEN_FOLDER.fullmatch(g)
        if match:
            return CommandMatch("folder.open", {"name": (match.group("name") or "").strip()})
        match = _OPEN_APP.fullmatch(g)
        if match:
            name = (match.group("name") or "").strip()
            if name and (name.startswith(_NOT_AN_APP) or "." in name):
                return None  # sites, routes, notes, files belong to other commands
            return CommandMatch("app.open", {"name": name})
        return None

    def handle(self, match, *, chat_id: str = "", channel: str = "voice") -> dict:
        from services.command_contract import ask_slot, result

        name = str(match.params.get("name") or "").strip(" ,.")
        if not name:
            group = "folder.open.ask_name" if match.id == "folder.open" else "app.open.ask_name"
            return ask_slot("name", group, "Что открыть, сэр?")
        if match.id == "folder.open":
            from services.sysadmin_service import SYSADMIN

            return result("done", SYSADMIN.execute("open_folder", {"target": name}).text)
        opened = APP_COMMANDS.app_control.open(name)
        status = "done" if opened.status in {"SUCCESS", "PARTIAL"} else "error"
        return result(status, opened.message)


OPEN = OpenService()
