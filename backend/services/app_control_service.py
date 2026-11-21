"""Verified application open/activate/close integration."""

from __future__ import annotations

from pathlib import Path

from services.application_service import ApplicationService
from services.window_control_service import (
    PROCESS_ALIASES,
    WINDOW_CONTROL,
    WindowActionResult,
)


class ApplicationControlService:
    def __init__(self, applications: ApplicationService | None = None, windows=None) -> None:
        self.applications = applications or ApplicationService(Path(__file__).resolve().parents[1])
        self.windows = windows or WINDOW_CONTROL

    @staticmethod
    def _processes_for(query: str, key: str = "", target: str = "") -> tuple[str, ...]:
        if key and key in PROCESS_ALIASES:
            return PROCESS_ALIASES[key]
        normalized = query.lower().strip()
        if normalized in PROCESS_ALIASES:
            return PROCESS_ALIASES[normalized]
        if target:
            name = Path(target).stem.lower()
            if name and name not in {"start", "telegram desktop"}:
                return (f"{name}.exe",)
        return ()

    def open(self, query: str, timeout: float = 12.0) -> WindowActionResult:
        existing = self.windows.find_for_query(query)
        if not existing:
            # Telegram and similar tray apps may keep a hidden main window
            # after WM_CLOSE.  Restoring it is safer than launching a second
            # process or guessing an AppX executable path.
            existing = self.windows.find_for_query(query, visible_only=False)
        if existing:
            activated = self.windows.activate(existing[0])
            if activated.status == "SUCCESS":
                activated = WindowActionResult(
                    "SUCCESS",
                    f"{existing[0].title} уже открыт и активирован.",
                    existing[0],
                )
            return activated
        try:
            item = self.applications.launch(query)
        except FileNotFoundError:
            return WindowActionResult("FAILED", f"Приложение «{query}» не найдено на этом компьютере.")
        except Exception as error:
            return WindowActionResult("FAILED", f"Не удалось запустить «{query}»: {error}")
        processes = self._processes_for(query, item.get("key", ""), item.get("target", ""))
        window = self.windows.wait_for_window(
            process_names=processes,
            title_contains=(str(item.get("name") or ""),),
            timeout=timeout,
        )
        if window is None and processes:
            window = self.windows.wait_for_window(process_names=processes, timeout=1.0)
        if window is None:
            return WindowActionResult(
                "PARTIAL",
                f"«{item.get('name') or query}» запущен, но окно не появилось. "
                "Возможно, приложение работает в фоне или требует входа.",
            )
        activated = self.windows.activate(window)
        if activated.status != "SUCCESS":
            return WindowActionResult("PARTIAL", f"Окно «{window.title}» найдено, но не активировано.", window)
        return WindowActionResult("SUCCESS", f"«{window.title}» открыт и активирован.", window)

    def close(self, query: str, timeout: float = 5.0) -> WindowActionResult:
        return self.windows.close_query(query, timeout=timeout)

    def activate(self, query: str) -> WindowActionResult:
        return self.windows.find_and_activate(query)

    def open_settings(self, uri: str = "ms-settings:") -> WindowActionResult:
        return self.windows.open_settings(uri)

    def open_tool(self, kind: str) -> WindowActionResult:
        return self.windows.open_tool(kind)

    def open_path(self, path: Path) -> WindowActionResult:
        return self.windows.open_path(path)

    def close_explorer(self) -> WindowActionResult:
        return self.windows.close_explorer_windows()


APP_CONTROL = ApplicationControlService()
