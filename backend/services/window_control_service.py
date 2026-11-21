"""Verified Windows window/application control.

The voice layer must never report success just because a launch function was
called.  This service checks the real top-level window, activation state and
the post-close state.  Forceful process termination is never performed here.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import psutil

try:
    import win32con
    import win32gui
    import win32process
except Exception:  # pragma: no cover - non-Windows fallback
    win32con = win32gui = win32process = None


@dataclass(frozen=True)
class WindowInfo:
    hwnd: int
    title: str
    pid: int
    process_name: str
    visible: bool
    minimized: bool
    rect: tuple[int, int, int, int]
    active: bool

    @property
    def area(self) -> int:
        left, top, right, bottom = self.rect
        return max(0, right - left) * max(0, bottom - top)


@dataclass(frozen=True)
class WindowActionResult:
    status: str  # SUCCESS / FAILED / PARTIAL / NEEDS_CONFIRMATION
    message: str
    window: WindowInfo | None = None


PROCESS_ALIASES = {
    "telegram": ("telegram.exe",),
    "chrome": ("chrome.exe",),
    "edge": ("msedge.exe",),
    "browser": ("chrome.exe", "msedge.exe", "firefox.exe", "opera.exe", "browser.exe"),
    "explorer": ("explorer.exe",),
    "settings": ("systemsettings.exe",),
    "notepad": ("notepad.exe",),
    "calculator": ("calculatorapp.exe", "calc.exe",),
    "task_manager": ("taskmgr.exe",),
    "device_manager": ("mmc.exe",),
    "disk_management": ("mmc.exe",),
}


class WindowControlService:
    def __init__(self) -> None:
        self.last_error = ""

    @property
    def available(self) -> bool:
        return win32gui is not None

    def _process_name(self, pid: int) -> str:
        try:
            return psutil.Process(pid).name().lower()
        except (psutil.Error, OSError):
            return ""

    def list_windows(self) -> list[WindowInfo]:
        if not self.available:
            return []
        active = win32gui.GetForegroundWindow()
        result: list[WindowInfo] = []

        def callback(hwnd, _):
            if not win32gui.IsWindow(hwnd):
                return
            title = win32gui.GetWindowText(hwnd).strip()
            if not title:
                return
            try:
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                rect = tuple(int(value) for value in win32gui.GetWindowRect(hwnd))
                visible = bool(win32gui.IsWindowVisible(hwnd))
                minimized = bool(win32gui.IsIconic(hwnd))
            except Exception:
                return
            result.append(
                WindowInfo(
                    hwnd=int(hwnd),
                    title=title,
                    pid=int(pid),
                    process_name=self._process_name(int(pid)),
                    visible=visible,
                    minimized=minimized,
                    rect=rect,
                    active=hwnd == active,
                )
            )

        win32gui.EnumWindows(callback, None)
        return result

    def find_windows(
        self,
        process_names: Iterable[str] = (),
        title_contains: Iterable[str] = (),
        *,
        visible_only: bool = True,
    ) -> list[WindowInfo]:
        processes = {str(name).lower() for name in process_names if name}
        titles = [str(name).lower() for name in title_contains if name]
        windows = self.list_windows()
        if visible_only:
            windows = [window for window in windows if window.visible]
        if processes:
            windows = [window for window in windows if window.process_name in processes]
        if titles:
            windows = [window for window in windows if any(token in window.title.lower() for token in titles)]
        return sorted(windows, key=lambda window: (window.active, window.area), reverse=True)

    def find_for_query(self, query: str, *, visible_only: bool = True) -> list[WindowInfo]:
        normalized = str(query or "").lower().strip()
        aliases = PROCESS_ALIASES.get(normalized, ())
        if normalized in {"settings", "параметры", "настройки"}:
            aliases = PROCESS_ALIASES["settings"]
        if not aliases:
            own_name = Path(normalized).stem
            aliases = (f"{own_name}.exe",) if own_name else ()
        windows = self.find_windows(aliases, visible_only=visible_only)
        if not windows:
            windows = self.find_windows(title_contains=(normalized,), visible_only=visible_only)
        ignored = {
            "просмотр медиа", "_q_titlebar", "qtrayiconmessagewindow",
            "gdi+ window (telegram.exe)", "msctfime ui", "default ime",
        }
        windows = [
            window for window in windows
            if window.title.lower() not in ignored
            and not window.title.lower().startswith(("gdi+", "_q_", "default ime"))
        ]
        return windows

    def active_window(self) -> WindowInfo | None:
        windows = self.list_windows()
        return next((window for window in windows if window.active), None)

    def activate(self, window: WindowInfo) -> WindowActionResult:
        if not self.available:
            return WindowActionResult("FAILED", "Windows API недоступен.")
        try:
            if not window.visible:
                win32gui.ShowWindow(window.hwnd, win32con.SW_SHOW)
            if window.minimized:
                win32gui.ShowWindow(window.hwnd, win32con.SW_RESTORE)
            win32gui.SetForegroundWindow(window.hwnd)
            time.sleep(0.25)
            if win32gui.GetForegroundWindow() != window.hwnd:
                return WindowActionResult("PARTIAL", f"Окно «{window.title}» найдено, но не стало активным.", window)
            return WindowActionResult("SUCCESS", f"Окно «{window.title}» активно.", window)
        except Exception as error:
            self.last_error = str(error)
            return WindowActionResult("FAILED", f"Не удалось активировать «{window.title}».", window)

    def find_and_activate(self, query: str) -> WindowActionResult:
        windows = self.find_for_query(query)
        if not windows:
            windows = self.find_for_query(query, visible_only=False)
        if not windows:
            return WindowActionResult("FAILED", f"Окно приложения «{query}» не найдено.")
        return self.activate(windows[0])

    def close_window(self, window: WindowInfo, timeout: float = 4.0) -> WindowActionResult:
        if not self.available:
            return WindowActionResult("FAILED", "Windows API недоступен.")
        try:
            from services.uia_service import UIA

            if UIA.close_button(window.hwnd):
                # Native title-bar close is the application's normal close
                # path; it may hide to tray, which is a PARTIAL result below.
                pass
            else:
                win32gui.PostMessage(window.hwnd, win32con.WM_CLOSE, 0, 0)
        except Exception as error:
            self.last_error = str(error)
            return WindowActionResult("FAILED", f"Не удалось отправить запрос закрытия «{window.title}».", window)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if not win32gui.IsWindow(window.hwnd) or not win32gui.IsWindowVisible(window.hwnd):
                break
            time.sleep(0.15)
        if win32gui.IsWindow(window.hwnd) and win32gui.IsWindowVisible(window.hwnd):
            return WindowActionResult("FAILED", f"Окно «{window.title}» не закрылось.", window)
        try:
            process = psutil.Process(window.pid)
            if process.is_running():
                return WindowActionResult(
                    "PARTIAL",
                    f"Окно «{window.title}» закрыто, но приложение осталось в фоне или трее.",
                    window,
                )
        except psutil.Error:
            pass
        return WindowActionResult("SUCCESS", f"Окно «{window.title}» закрыто.", window)

    def close_query(self, query: str, timeout: float = 4.0) -> WindowActionResult:
        processes = PROCESS_ALIASES.get(query.lower())
        windows = self.find_windows(processes) if processes else self.find_for_query(query)
        if not windows:
            known = processes or ()
            running = [proc for proc in psutil.process_iter(["name"]) if str(proc.info.get("name", "")).lower() in known]
            if running:
                return WindowActionResult("PARTIAL", f"Окно «{query}» не найдено, процесс работает в фоне.")
            return WindowActionResult("FAILED", f"Приложение «{query}» не запущено.")
        results = [self.close_window(window, timeout) for window in windows]
        if all(result.status == "SUCCESS" for result in results):
            return WindowActionResult("SUCCESS", f"Окно «{windows[0].title}» закрыто.", windows[0])
        if any(result.status == "FAILED" for result in results):
            return WindowActionResult("FAILED", f"Окно «{windows[0].title}» не закрылось.", windows[0])
        return WindowActionResult(
            "PARTIAL",
            f"Окно «{windows[0].title}» закрыто, но приложение осталось в фоне или трее.",
            windows[0],
        )

    def wait_for_window(
        self,
        *,
        process_names: Iterable[str] = (),
        title_contains: Iterable[str] = (),
        timeout: float = 12.0,
    ) -> WindowInfo | None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            windows = self.find_windows(process_names, title_contains)
            if windows:
                return windows[0]
            time.sleep(0.2)
        return None

    # ------------------------------------------------------------------
    # filesystem navigation verification
    # ------------------------------------------------------------------

    def explorer_locations(self) -> list[Path]:
        if not self.available:
            return []
        try:
            import win32com.client

            shell = win32com.client.Dispatch("Shell.Application")
            paths = []
            for window in shell.Windows():
                try:
                    if str(window.FullName).lower().endswith("explorer.exe"):
                        url = str(window.LocationURL or "")
                        if url.startswith("file:///"):
                            paths.append(Path(url[8:].replace("/", "\\")))
                        elif window.LocationName:
                            paths.append(Path(str(window.LocationName)))
                except Exception:
                    continue
            return paths
        except Exception:
            return []

    def open_path(self, path: Path) -> WindowActionResult:
        target = Path(path)
        if not target.exists():
            return WindowActionResult("FAILED", f"Папка {target} не найдена.")
        before = {str(item).lower() for item in self.explorer_locations()}
        try:
            os.startfile(str(target))
        except OSError as error:
            return WindowActionResult("FAILED", f"Не удалось открыть {target}: {error}")
        deadline = time.monotonic() + 5.0
        expected = str(target).rstrip("\\").lower()
        while time.monotonic() < deadline:
            locations = self.explorer_locations()
            if any(str(location).rstrip("\\").lower() == expected for location in locations):
                return WindowActionResult("SUCCESS", f"Проводник открыт: {target}.")
            new_locations = [str(item).lower() for item in locations if str(item).lower() not in before]
            if new_locations:
                return WindowActionResult("SUCCESS", f"Проводник открыт: {target}.")
            time.sleep(0.2)
        return WindowActionResult("FAILED", f"Проводник не подтвердил открытие {target}.")

    def close_explorer_windows(self) -> WindowActionResult:
        windows = self.find_windows(("explorer.exe",))
        if not windows:
            return WindowActionResult("FAILED", "Открытые окна Проводника не найдены.")
        for window in windows:
            try:
                win32gui.PostMessage(window.hwnd, win32con.WM_CLOSE, 0, 0)
            except Exception:
                continue
        time.sleep(0.5)
        remaining = self.find_windows(("explorer.exe",))
        if remaining:
            return WindowActionResult("PARTIAL", f"Закрыто не все окна Проводника: осталось {len(remaining)}.")
        return WindowActionResult("SUCCESS", "Окна Проводника закрыты.")

    def open_settings(self, uri: str = "ms-settings:") -> WindowActionResult:
        try:
            os.startfile(uri)
        except OSError as error:
            return WindowActionResult("FAILED", f"Не удалось открыть Параметры Windows: {error}")
        window = self.wait_for_window(process_names=("systemsettings.exe",), timeout=8.0)
        if window is None:
            return WindowActionResult("FAILED", "Параметры Windows не открылись.")
        activated = self.activate(window)
        if activated.status != "SUCCESS":
            return WindowActionResult("PARTIAL", "Окно Параметров найдено, но не активировано.", window)
        return WindowActionResult("SUCCESS", "Параметры Windows открыты.", window)

    def open_tool(self, kind: str) -> WindowActionResult:
        commands = {
            "task_manager": ("taskmgr.exe", ()),
            "device_manager": ("devmgmt.msc", ("mmc.exe",)),
            "disk_management": ("diskmgmt.msc", ("mmc.exe",)),
        }
        if kind not in commands:
            return WindowActionResult("FAILED", f"Неизвестный системный инструмент: {kind}")
        command, processes = commands[kind]
        try:
            os.startfile(command)
        except OSError as error:
            return WindowActionResult("FAILED", f"Не удалось открыть {command}: {error}")
        window = self.wait_for_window(process_names=processes, timeout=8.0)
        if window is None:
            return WindowActionResult("FAILED", f"Окно {command} не появилось.")
        activated = self.activate(window)
        if activated.status != "SUCCESS":
            return WindowActionResult("PARTIAL", f"Окно {command} найдено, но не активировано.", window)
        return WindowActionResult("SUCCESS", f"Системный инструмент открыт: {window.title}.", window)


WINDOW_CONTROL = WindowControlService()
