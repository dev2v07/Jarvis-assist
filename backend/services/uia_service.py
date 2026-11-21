"""Small Windows UI Automation adapter for verified native interactions."""

from __future__ import annotations

from typing import Iterable


class UIAutomationService:
    def __init__(self) -> None:
        self._available = None

    def _create(self):
        import comtypes
        import comtypes.client
        from comtypes.gen import UIAutomationClient as UIA

        comtypes.CoInitialize()
        automation = comtypes.client.CreateObject(
            UIA.CUIAutomation, interface=UIA.IUIAutomation
        )
        return comtypes, automation, UIA

    def close_button(self, hwnd: int) -> bool:
        """Invoke a native Close/Закрыть button if the app exposes one."""
        try:
            comtypes, automation, UIA = self._create()
            try:
                window = automation.ElementFromHandle(int(hwnd))
                if window is None:
                    return False
                condition = automation.CreateTrueCondition()
                elements = window.FindAll(UIA.TreeScope_Descendants, condition)
                for index in range(min(elements.Length, 400)):
                    element = elements.GetElement(index)
                    if element.CurrentControlType != UIA.UIA_ButtonControlTypeId:
                        continue
                    name = str(element.CurrentName or "").strip().lower()
                    if name not in {"закрыть", "close", "закрыть окно"}:
                        continue
                    try:
                        pattern = element.GetCurrentPattern(UIA.UIA_InvokePatternId)
                    except Exception:
                        continue
                    pattern.QueryInterface(UIA.IUIAutomationInvokePattern).Invoke()
                    return True
            finally:
                try:
                    comtypes.CoUninitialize()
                except Exception:
                    pass
        except Exception:
            return False
        return False

    def focused_value(self) -> str | None:
        try:
            comtypes, automation, UIA = self._create()
            try:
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
            finally:
                try:
                    comtypes.CoUninitialize()
                except Exception:
                    pass
        except Exception:
            return None
        return None

    def element_names(self, hwnd: int, control_types: Iterable[int] = (), limit: int = 200) -> list[str]:
        try:
            comtypes, automation, UIA = self._create()
            try:
                window = automation.ElementFromHandle(int(hwnd))
                if window is None:
                    return []
                elements = window.FindAll(UIA.TreeScope_Descendants, automation.CreateTrueCondition())
                names = []
                wanted = set(control_types)
                for index in range(min(elements.Length, limit)):
                    element = elements.GetElement(index)
                    if wanted and element.CurrentControlType not in wanted:
                        continue
                    name = str(element.CurrentName or "").strip()
                    if name:
                        names.append(name)
                return names
            finally:
                try:
                    comtypes.CoUninitialize()
                except Exception:
                    pass
        except Exception:
            return []


UIA = UIAutomationService()
