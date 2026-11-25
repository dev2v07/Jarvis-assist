"""Bounded SYSADMIN 1.0 service.

This is the single entry point for Windows system queries and actions used by
the chat pipeline.  It reuses the existing application/filesystem/power
services and deliberately exposes only fixed, named operations.  No free-form
shell or PowerShell from user text or model output is accepted.

Risk classes:
* ``safe``      - read-only information, opening a system tool, launching a
                  known application, folder or screenshot (no confirmation);
* ``state``     - changes a state (mute/unmute/volume/close app): confirmation;
* ``critical``  - shutdown/reboot: confirmation and the existing
                  WindowsActionExecutor boundary.
"""

from __future__ import annotations

import os
import platform
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psutil

from config import STORAGE_PATHS, WORKSPACE_DIR
from services.action_executor import WindowsActionExecutor
from services.application_service import ApplicationService
from services.filesystem_service import FileSystemService

try:  # Optional, same optional dependency as PerformanceAgent.
    import GPUtil
except Exception:  # pragma: no cover - optional environment
    GPUtil = None


BASE_DIR = Path(__file__).resolve().parents[1]
CONFIRMATION_TTL_SECONDS = 120.0


@dataclass
class PendingAction:
    chat_id: str
    action: str
    params: dict[str, Any]
    description: str
    created_at: float
    token: str = ""


@dataclass
class ActionResult:
    text: str
    risk: str = "safe"
    requires_confirmation: bool = False


class SysadminService:
    SAFE_ACTIONS = {
        "status", "memory", "cpu", "disks", "hardware", "top",
        "open_task_manager", "open_device_manager", "open_disk_management",
        "open_settings", "open_folder", "launch_app", "screenshot",
        "app_command", "plugin", "figma", "clock", "command_service",
    }
    STATE_ACTIONS = {"mute", "unmute", "volume", "close_app"}
    CRITICAL_ACTIONS = {"shutdown", "reboot"}
    ALLOWED_ACTIONS = SAFE_ACTIONS | STATE_ACTIONS | CRITICAL_ACTIONS
    PROTECTED_PROCESSES = {
        "system", "system idle process", "csrss.exe", "winlogon.exe",
        "wininit.exe", "services.exe", "lsass.exe", "smss.exe",
        "explorer.exe", "python.exe", "pythonw.exe", "jarvis.exe",
    }

    def __init__(
        self,
        *,
        application_service: ApplicationService | None = None,
        filesystem_service: FileSystemService | None = None,
        power_executor: WindowsActionExecutor | None = None,
    ) -> None:
        self.applications = application_service or ApplicationService(BASE_DIR)
        self.filesystem = filesystem_service or FileSystemService(
            BASE_DIR, workspace_dir=WORKSPACE_DIR, db_path=STORAGE_PATHS.filesystem_index
        )
        self.power = power_executor or WindowsActionExecutor()
        self._pending: dict[str, PendingAction] = {}
        self._cancelled_at: dict[str, float] = {}

    # ------------------------------------------------------------------
    # entry points
    # ------------------------------------------------------------------

    def execute(self, action: str, params: dict[str, Any] | None = None, *, chat_id: str = "default") -> ActionResult:
        action = str(action or "").strip().lower()
        params = dict(params or {})
        if action not in self.ALLOWED_ACTIONS:
            return ActionResult("Эта системная операция не поддерживается.")
        risk = self.risk_of(action)
        if risk != "safe":
            pending = self._create_pending(chat_id, action, params)
            return ActionResult(
                self._confirmation_text(pending),
                risk=risk,
                requires_confirmation=True,
            )
        return ActionResult(self._run(action, params), risk=risk)

    def risk_of(self, action: str) -> str:
        if action in self.CRITICAL_ACTIONS:
            return "critical"
        if action in self.STATE_ACTIONS:
            return "state"
        return "safe"

    def pending_for(self, chat_id: str) -> PendingAction | None:
        pending = self._pending.get(str(chat_id))
        if pending is None:
            return None
        if time.monotonic() - pending.created_at > CONFIRMATION_TTL_SECONDS:
            self._pending.pop(str(chat_id), None)
            self._cancelled_at[str(chat_id)] = time.monotonic()
            return None
        return pending

    def cancel(self, chat_id: str, *, remember: bool = False) -> bool:
        removed = self._pending.pop(str(chat_id), None) is not None
        if remember:
            self._cancelled_at[str(chat_id)] = time.monotonic()
        return removed

    def consume_cancelled_confirmation(self, chat_id: str, command: str) -> str | None:
        """Handle a bare yes/no after a proposal was cancelled or expired.

        Without this guard an ordinary social model can respond to a dangling
        "да" with a false claim that a system action is starting.  The reply is
        a fixed, truthful cancellation notice and never executes anything.
        """
        chat_key = str(chat_id)
        timestamp = self._cancelled_at.get(chat_key)
        if timestamp is None:
            return None
        if time.monotonic() - timestamp > CONFIRMATION_TTL_SECONDS:
            self._cancelled_at.pop(chat_key, None)
            return None
        normalized = " ".join(str(command or "").lower().replace("ё", "е").split())
        if normalized in {"да", "подтверждаю", "подтвердить", "выполняй", "yes", "y"}:
            self._cancelled_at.pop(chat_key, None)
            return "Системное действие было отменено или его время истекло. Ничего не выполняется."
        if normalized in {"нет", "отмена", "отменить", "не надо", "no", "n"}:
            self._cancelled_at.pop(chat_key, None)
            return "Системное действие уже отменено. Ничего не выполняется."
        self._cancelled_at.pop(chat_key, None)
        return None

    def resolve(self, chat_id: str, command: str) -> str | None:
        """Resolve a yes/no reply for the pending action of one chat."""
        pending = self.pending_for(chat_id)
        if pending is None:
            return None
        normalized = " ".join(str(command or "").lower().replace("ё", "е").split())
        if normalized in {"да", "подтверждаю", "подтвердить", "выполняй", "yes", "y"}:
            # Re-validate the stored action instead of trusting the reply text.
            if pending.action not in self.ALLOWED_ACTIONS:
                self._pending.pop(str(chat_id), None)
                return "Действие отменено: операция больше не разрешена."
            self._pending.pop(str(chat_id), None)
            risk = self.risk_of(pending.action)
            try:
                result = self._run(pending.action, pending.params, confirmed=True)
            except Exception:
                return "Системная операция не выполнена. Проверьте права и повторите попытку."
            return f"Подтверждение получено.\n{result}" if risk != "safe" else result
        if normalized in {"нет", "отмена", "отменить", "не надо", "no", "n"}:
            self._pending.pop(str(chat_id), None)
            return "Системная операция отменена."
        return None

    # ------------------------------------------------------------------
    # pending proposal
    # ------------------------------------------------------------------

    def _create_pending(self, chat_id: str, action: str, params: dict[str, Any]) -> PendingAction:
        description = self._describe(action, params)
        pending = PendingAction(
            chat_id=str(chat_id),
            action=action,
            params=dict(params),
            description=description,
            created_at=time.monotonic(),
            token=f"{action}:{int(time.time())}",
        )
        self._pending[str(chat_id)] = pending
        return pending

    def _confirmation_text(self, pending: PendingAction) -> str:
        return (
            f"Требуется подтверждение: {pending.description}\n"
            "Ответьте «да» или «нет» в течение 2 минут. "
            "Подтверждение относится только к этому действию."
        )

    def _describe(self, action: str, params: dict[str, Any]) -> str:
        descriptions = {
            "mute": "выключить звук",
            "unmute": "включить звук",
            "volume": f"установить громкость {params.get('percent', '?')}%",
            "close_app": f"закрыть приложение {params.get('target', '')}",
            "shutdown": "выключить компьютер",
            "reboot": "перезагрузить компьютер",
        }
        return descriptions.get(action, action)

    # ------------------------------------------------------------------
    # execution
    # ------------------------------------------------------------------

    def _run(self, action: str, params: dict[str, Any], *, confirmed: bool = False) -> str:
        if action == "status":
            return self.system_report()
        if action == "memory":
            return self.memory_report()
        if action == "cpu":
            return self.cpu_report()
        if action == "disks":
            return self.disks_report(params.get("drive"))
        if action == "hardware":
            return self.hardware_report()
        if action == "top":
            return self.top_report()
        if action in {"open_task_manager", "open_device_manager", "open_disk_management", "open_settings"}:
            return self._open_tool(action)
        if action == "open_folder":
            return self._open_folder(str(params.get("target") or ""))
        if action == "launch_app":
            return self._launch_app(str(params.get("target") or ""))
        if action == "screenshot":
            return self._screenshot()
        if action == "app_command":
            return self._app_command(params)
        if action == "clock":
            from services.clock_answers import answer as clock_answer

            return clock_answer(str(params.get("text") or "")) or "Не понял вопрос о времени."
        if action == "command_service":
            # Reminders, notes, calendar, game mode, routes (shared with voice).
            from services.command_bridge import COMMANDS

            outcome = COMMANDS.handle(
                str(params.get("text") or ""), chat_id=str(params.get("chat_id") or "text"), channel="text",
            )
            return str((outcome or {}).get("text") or "Команда не распознана.")
        if action == "plugin":
            from services.plugin_service import PLUGINS

            reply = PLUGINS.handle(str(params.get("text") or ""))
            return reply.text if reply else "Подходящий плагин не найден или выключен."
        if action == "figma":
            from services.figma_mcp_service import FIGMA

            return FIGMA.handle(str(params.get("text") or "")) or "Команда Figma не распознана."
        if action == "mute":
            return self._set_mute(True)
        if action == "unmute":
            return self._set_mute(False)
        if action == "volume":
            return self._set_volume(params.get("percent"))
        if action == "close_app":
            return self._close_app(str(params.get("target") or ""), confirmed=confirmed)
        if action in {"shutdown", "reboot"}:
            if not confirmed:
                return "Критическая операция требует подтверждения."
            return self._power(action)
        return "Системная операция не поддерживается."

    def system_report(self) -> str:
        try:
            memory = psutil.virtual_memory()
            cpu = psutil.cpu_percent(interval=0.2)
            disks = self._disk_lines()
            gpu = self._gpu_line()
            return (
                f"Состояние компьютера:\n"
                f"CPU: {cpu:.1f}%\n"
                f"RAM: {memory.percent:.1f}% "
                f"({self._gb(memory.used)} из {self._gb(memory.total)} ГБ, "
                f"свободно {self._gb(memory.available)} ГБ)\n"
                + "\n".join(disks)
                + gpu
            )
        except Exception:
            return "Системная информация временно недоступна."

    def memory_report(self) -> str:
        try:
            memory = psutil.virtual_memory()
            return (
                f"Оперативная память: занято {memory.percent:.1f}% "
                f"({self._gb(memory.used)} из {self._gb(memory.total)} ГБ), "
                f"свободно {self._gb(memory.available)} ГБ."
            )
        except Exception:
            return "Информация об оперативной памяти недоступна."

    def cpu_report(self) -> str:
        try:
            cpu = psutil.cpu_percent(interval=0.2)
            cores = psutil.cpu_count(logical=True) or 0
            return f"Загрузка процессора: {cpu:.1f}% ({cores} логических ядер)."
        except Exception:
            return "Информация о процессоре недоступна."

    def disks_report(self, drive: str | None = None) -> str:
        try:
            lines = self._disk_lines(str(drive) if drive else None)
            return "Диски:\n" + "\n".join(lines) if lines else "Диски не обнаружены."
        except Exception:
            return "Информация о дисках недоступна."

    def hardware_report(self) -> str:
        try:
            memory = psutil.virtual_memory()
            return (
                f"Компьютер: {platform.machine()} / {platform.system()} {platform.release()}\n"
                f"Процессор: {platform.processor() or 'неизвестен'} "
                f"({psutil.cpu_count(logical=True) or 0} логических ядер)\n"
                f"Оперативная память: {self._gb(memory.total)} ГБ\n"
                f"Устройства: {len(psutil.disk_partitions(all=False))} дисков"
            )
        except Exception:
            return "Характеристики компьютера недоступны."

    def top_report(self) -> str:
        try:
            cores = psutil.cpu_count(logical=True) or 1
            processes = list(psutil.process_iter(["pid", "name", "memory_percent"]))
            for process in processes:
                process.cpu_percent(None)
            time.sleep(0.3)
            rows = []
            for process in processes:
                try:
                    info = process.info
                    name = str(info.get("name") or "?")
                    if name.lower() in {"system idle process", "idle", "system"}:
                        continue
                    cpu = float(process.cpu_percent(None) or 0.0) / cores
                    rows.append((name, cpu, float(info.get("memory_percent") or 0.0)))
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
            rows.sort(key=lambda item: (item[1], item[2]), reverse=True)
            top = "\n".join(
                f"{name}: CPU {cpu:.1f}%, RAM {memory:.1f}%"
                for name, cpu, memory in rows[:5]
            )
            return "Наибольшая нагрузка:\n" + top if top else "Активные процессы не найдены."
        except Exception:
            return "Список процессов недоступен."

    def _open_tool(self, action: str) -> str:
        commands = {
            "open_task_manager": ["taskmgr.exe"],
            "open_device_manager": ["devmgmt.msc"],
            "open_disk_management": ["diskmgmt.msc"],
            "open_settings": ["ms-settings:"],
        }
        try:
            os.startfile(commands[action][0])
            labels = {
                "open_task_manager": "Диспетчер задач открыт.",
                "open_device_manager": "Диспетчер устройств открыт.",
                "open_disk_management": "Управление дисками открыто.",
                "open_settings": "Настройки Windows открыты.",
            }
            return labels[action]
        except OSError:
            return "Не удалось открыть системный инструмент."

    def _open_folder(self, target: str) -> str:
        target = str(target or "").strip()
        if not target:
            return "Не указана папка."
        normalized = target.rstrip("\\/")
        if (
            len(normalized) == 1 and normalized.isalpha()
        ) or (
            len(normalized) == 2 and normalized[0].isalpha() and normalized[1] == ":"
        ):
            letter = normalized[0].upper()
            root = Path(f"{letter}:\\")
            if not root.exists():
                return f"Диск {letter} не найден."
            try:
                os.startfile(str(root))
                return f"Открываю диск {letter}."
            except OSError:
                return f"Не удалось открыть диск {letter}."
        try:
            path = self.filesystem.open_folder(target)
            return f"Открываю папку {path.name}."
        except FileNotFoundError:
            return f"Папку {target} найти не удалось."
        except Exception:
            return "Не удалось открыть папку."

    def _launch_app(self, target: str) -> str:
        if not target:
            return "Не указано приложение."
        try:
            # Verified open: activates an already running window instead of
            # starting a second copy and reports whether a window appeared.
            from services.app_control_service import APP_CONTROL

            return APP_CONTROL.open(target).message
        except Exception:
            return "Не удалось запустить приложение."

    def _screenshot(self) -> str:
        return self._app_command({"action": "screenshot"})

    def _app_command(self, params: dict[str, Any]) -> str:
        from services.app_command_service import APP_COMMANDS, AppCommand

        command = AppCommand(
            str(params.get("action") or ""),
            target=str(params.get("target") or ""),
            text=str(params.get("text") or ""),
        )
        result = APP_COMMANDS.execute(command)
        if command.action == "screenshot" and result.status == "SUCCESS":
            return f"{result.message} Скриншот сохранён: {result.path}"
        return result.message

    def _set_mute(self, muted: bool) -> str:
        try:
            from computer_control import set_system_mute
            set_system_mute(muted)
            return "Звук выключен." if muted else "Звук включён."
        except Exception:
            return "Не удалось изменить состояние звука."

    def _set_volume(self, percent) -> str:
        try:
            value = max(0, min(100, int(percent)))
        except (TypeError, ValueError):
            return "Не указана громкость."
        try:
            from pycaw.pycaw import AudioUtilities
            device = AudioUtilities.GetSpeakers()
            endpoint = getattr(device, "EndpointVolume", None)
            if endpoint is None:
                from ctypes import POINTER, cast
                from comtypes import CLSCTX_ALL
                from pycaw.pycaw import IAudioEndpointVolume
                interface = device.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
                endpoint = cast(interface, POINTER(IAudioEndpointVolume))
            endpoint.SetMasterVolumeLevelScalar(value / 100.0, None)
            return f"Громкость установлена на {value}%."
        except Exception:
            return "Не удалось изменить громкость."

    def _close_app(self, target: str, *, confirmed: bool) -> str:
        if not confirmed:
            return "Закрытие приложения требует подтверждения."
        if not target:
            return "Не указано приложение."
        lowered = target.lower()
        if lowered in self.PROTECTED_PROCESSES:
            return "Это системный процесс; закрывать его нельзя."
        # Prefer the application's own close path (title-bar close/WM_CLOSE):
        # it lets the app save state or ask about unsaved work.  Killing the
        # process is only the fallback when no window exists.
        try:
            from services.app_command_service import APP_COMMANDS

            windows = APP_COMMANDS.resolve_windows(target)
        except Exception:
            windows = []
        windows = [w for w in windows if w.process_name not in self.PROTECTED_PROCESSES]
        if windows:
            from services.window_control_service import WINDOW_CONTROL

            return WINDOW_CONTROL.close_window(windows[0]).message
        closed = []
        for process in psutil.process_iter(["pid", "name"]):
            name = str(process.info.get("name") or "")
            if lowered in name.lower() or name.lower() == lowered:
                if name.lower() in self.PROTECTED_PROCESSES:
                    continue
                try:
                    process.terminate()
                    closed.append(name)
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
        return f"Закрыто: {', '.join(sorted(set(closed)))}." if closed else f"Приложение {target} не запущено."

    def _power(self, action: str) -> str:
        try:
            self.power.execute_power(action, confirmed=True)
            return "Выключаю компьютер." if action == "shutdown" else "Перезагружаю компьютер."
        except Exception:
            return "Не удалось выполнить системную операцию."

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _gb(value: float) -> str:
        return f"{value / (1024 ** 3):.1f}"

    def _disk_lines(self, drive: str | None = None) -> list[str]:
        lines = []
        drive = (drive or "").strip().upper().rstrip(":")[:1]
        for partition in psutil.disk_partitions(all=False):
            if drive and not partition.device.upper().startswith(drive + ":"):
                continue
            try:
                usage = psutil.disk_usage(partition.mountpoint)
            except (PermissionError, OSError):
                continue
            lines.append(
                f"{partition.device} {self._gb(usage.free)} ГБ свободно "
                f"из {self._gb(usage.total)} ГБ ({usage.percent:.0f}% занято)"
            )
        return lines

    @staticmethod
    def _gpu_line() -> str:
        if GPUtil is None:
            return "\nGPU: недоступен"
        try:
            gpus = GPUtil.getGPUs()
            if not gpus:
                return "\nGPU: не обнаружен"
            return f"\nGPU: {round(gpus[0].load * 100)}%"
        except Exception:
            return "\nGPU: недоступен"


SYSADMIN = SysadminService()
