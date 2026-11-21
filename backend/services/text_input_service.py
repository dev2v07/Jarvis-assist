"""Clipboard-based text insertion that never sends a message."""

from __future__ import annotations

import time
from dataclasses import dataclass

from services.window_control_service import WINDOW_CONTROL, WindowInfo

try:
    import pyautogui
    import pyperclip
except Exception:  # pragma: no cover
    pyautogui = pyperclip = None


@dataclass(frozen=True)
class TextInsertResult:
    status: str  # SUCCESS / FAILED / PARTIAL
    message: str
    target: WindowInfo | None = None


class TextInputService:
    PROTECTED_TITLES = ("jarvis", "game coach")

    def _read_focused_text(self) -> str | None:
        """Read the focused UI Automation value when the app exposes it."""
        try:
            import comtypes
            import comtypes.client
            from comtypes.gen import UIAutomationClient as UIA

            comtypes.CoInitialize()
            automation = comtypes.client.CreateObject(
                UIA.CUIAutomation, interface=UIA.IUIAutomation
            )
            element = automation.GetFocusedElement()
            if element is None:
                return None
            for pattern_id in (UIA.UIA_ValuePatternId, UIA.UIA_TextPatternId):
                try:
                    pattern = element.GetCurrentPattern(pattern_id)
                except Exception:
                    continue
                if pattern_id == UIA.UIA_ValuePatternId:
                    value = pattern.QueryInterface(UIA.IUIAutomationValuePattern)
                    return str(value.CurrentValue or "")
                text = pattern.QueryInterface(UIA.IUIAutomationTextPattern)
                return str(text.DocumentRange.GetText(-1) or "")
        except Exception:
            return None
        finally:
            try:
                import comtypes

                comtypes.CoUninitialize()
            except Exception:
                pass

    def active_target(self) -> WindowInfo | None:
        window = WINDOW_CONTROL.active_window()
        if window is None:
            return None
        if window.process_name in {"explorer.exe"} and window.title in {"", "Program Manager"}:
            return None
        if any(token in window.title.lower() for token in self.PROTECTED_TITLES):
            return None
        return window

    def insert(self, text: str, *, restore_clipboard: bool = True) -> TextInsertResult:
        text = str(text or "")
        if not text.strip():
            return TextInsertResult("FAILED", "Нет распознанного текста для вставки.")
        target = self.active_target()
        if target is None:
            return TextInsertResult(
                "FAILED",
                "Нет активного текстового окна. Сначала откройте Telegram или поле ввода.",
            )
        if pyautogui is None or pyperclip is None:
            return TextInsertResult("FAILED", "Вставка текста недоступна: нет clipboard-модулей.", target)
        previous = None
        try:
            previous = pyperclip.paste()
        except Exception:
            previous = None
        try:
            before = self._read_focused_text()
            pyperclip.copy(text)
            time.sleep(0.12)
            pyautogui.hotkey("ctrl", "v")
            # Give the foreground app time to consume the clipboard before it
            # is restored.  Restoring too early can paste the old clipboard.
            time.sleep(0.45)
            after = self._read_focused_text()
            current = WINDOW_CONTROL.active_window()
            if current is None or current.hwnd != target.hwnd:
                return TextInsertResult(
                    "PARTIAL",
                    "Текст передан, но активное окно сменилось во время вставки.",
                    target,
                )
            if after is not None:
                if text.strip() and text.strip() in after:
                    return TextInsertResult("SUCCESS", f"Текст вставлен в «{target.title}».", target)
                if before is not None and after != before:
                    return TextInsertResult("SUCCESS", f"Текст вставлен в «{target.title}».", target)
                return TextInsertResult(
                    "PARTIAL",
                    "Вставка отправлена, но текст не подтверждён в активном поле.",
                    target,
                )
            return TextInsertResult(
                "PARTIAL",
                f"Текст передан в «{target.title}»; приложение не предоставляет проверку поля.",
                target,
            )
        except Exception as error:
            return TextInsertResult("FAILED", f"Не удалось вставить текст: {error}", target)
        finally:
            if restore_clipboard and previous is not None:
                try:
                    pyperclip.copy(previous)
                except Exception:
                    pass


TEXT_INPUT = TextInputService()
