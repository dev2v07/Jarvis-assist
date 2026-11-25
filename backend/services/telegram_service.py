"""Telegram Desktop navigation without private APIs or automatic sending."""

from __future__ import annotations

import time

from services.app_control_service import APP_CONTROL
from services.window_control_service import WINDOW_CONTROL, WindowActionResult

try:
    import pyautogui
    import pyperclip
except Exception:  # pragma: no cover
    pyautogui = pyperclip = None


class TelegramService:
    def open(self) -> WindowActionResult:
        return APP_CONTROL.open("telegram")

    def open_chat(self, contact: str) -> WindowActionResult:
        from services.edition_service import feature_allowed, pro_message

        if not feature_allowed("telegram"):
            return WindowActionResult("FAILED", pro_message("telegram"))
        contact = " ".join(str(contact or "").split()).strip()
        if not contact:
            return WindowActionResult("FAILED", "Не указано имя контакта.")
        opened = self.open()
        if opened.status not in {"SUCCESS", "PARTIAL"} or opened.window is None:
            return opened
        if pyautogui is None or pyperclip is None:
            return WindowActionResult("FAILED", "Управление Telegram недоступно: нет keyboard-модулей.", opened.window)
        activated = WINDOW_CONTROL.activate(opened.window)
        if activated.status != "SUCCESS":
            return activated
        previous = None
        try:
            previous = pyperclip.paste()
        except Exception:
            previous = None
        try:
            # Telegram's in-app search.  Do not press Enter: selecting the first
            # result would violate the requirement for an unambiguous match.
            pyautogui.hotkey("ctrl", "f")
            time.sleep(0.25)
            pyperclip.copy(contact)
            pyautogui.hotkey("ctrl", "v")
            time.sleep(0.45)
            active = WINDOW_CONTROL.active_window()
            if active is None or active.hwnd != opened.window.hwnd:
                return WindowActionResult("PARTIAL", "Поиск открыт, но окно Telegram потеряло фокус.", opened.window)
            return WindowActionResult(
                "NEEDS_CONFIRMATION",
                f"Поиск в Telegram открыт по запросу «{contact}». "
                "Выберите нужный контакт вручную; сообщение не отправлялось.",
                opened.window,
            )
        except Exception as error:
            return WindowActionResult("FAILED", f"Не удалось открыть поиск Telegram: {error}", opened.window)
        finally:
            if previous is not None:
                try:
                    pyperclip.copy(previous)
                except Exception:
                    pass


TELEGRAM = TelegramService()
