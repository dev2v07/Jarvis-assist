"""FILE 1.0 orchestration and confirmation gate.

FileSystemService owns all safe filesystem primitives and PathSecurity.  This
service decides when a destructive/overwriting operation needs an explicit
confirmation, binds that confirmation to one chat and one operation, and
revalidates the stored operation on confirmation.  It is intentionally small
because PolicyManager currently has no UI channel for permission requests.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from config import STORAGE_PATHS, WORKSPACE_DIR
from services.filesystem_service import FileSystemService
from services.path_security import FileConfirmationRequired, PathSecurityError


CONFIRMATION_TTL_SECONDS = 120.0


@dataclass
class PendingFileAction:
    chat_id: str
    action: str
    params: dict[str, Any]
    description: str
    created_at: float


@dataclass
class FileResult:
    text: str
    requires_confirmation: bool = False


class FileOperationService:
    CONFIRMABLE_ACTIONS = {"write", "append", "replace", "copy", "move", "rename", "delete"}

    def __init__(self, filesystem: FileSystemService | None = None) -> None:
        self.filesystem = filesystem or FileSystemService(
            Path(__file__).resolve().parents[1],
            workspace_dir=WORKSPACE_DIR,
            db_path=STORAGE_PATHS.filesystem_index,
        )
        self._pending: dict[str, PendingFileAction] = {}
        self._cancelled_at: dict[str, float] = {}

    def perform(self, action: str, params: dict[str, Any] | None = None, *, chat_id: str = "default") -> FileResult:
        action = str(action or "").strip().lower()
        params = dict(params or {})
        if action not in {"list", "read", "create_dir", "create_file", "write", "append", "replace", "copy", "move", "rename", "delete", "search", "info", "largest"}:
            return FileResult("Файловая операция не поддерживается.")
        try:
            if action == "delete":
                return self._propose_delete(params, chat_id)
            if action in {"write", "append", "replace", "copy", "move", "rename"}:
                proposal = self._proposal_if_destructive(action, params, chat_id)
                if proposal is not None:
                    return proposal
            return FileResult(self._run(action, params, confirmed=False))
        except (PathSecurityError, FileConfirmationRequired) as error:
            self._cancelled_at[str(chat_id)] = time.monotonic()
            return FileResult(str(error))
        except Exception as error:
            self._cancelled_at[str(chat_id)] = time.monotonic()
            return FileResult(self._friendly_error(error))

    def pending_for(self, chat_id: str) -> PendingFileAction | None:
        key = str(chat_id)
        pending = self._pending.get(key)
        if pending is None:
            return None
        if time.monotonic() - pending.created_at > CONFIRMATION_TTL_SECONDS:
            self._pending.pop(key, None)
            self._cancelled_at[key] = time.monotonic()
            return None
        return pending

    def cancel(self, chat_id: str, *, remember: bool = False) -> bool:
        key = str(chat_id)
        removed = self._pending.pop(key, None) is not None
        if remember:
            self._cancelled_at[key] = time.monotonic()
        return removed

    def resolve(self, chat_id: str, command: str) -> str | None:
        pending = self.pending_for(chat_id)
        if pending is None:
            return None
        normalized = " ".join(str(command or "").lower().replace("ё", "е").split())
        if normalized in {"да", "подтверждаю", "подтвердить", "выполняй", "yes", "y"}:
            if pending.action not in self.CONFIRMABLE_ACTIONS:
                self._pending.pop(str(chat_id), None)
                return "Файловая операция отменена: действие больше не разрешено."
            self._pending.pop(str(chat_id), None)
            try:
                return f"Подтверждение получено.\n{self._run(pending.action, pending.params, confirmed=True)}"
            except Exception as error:
                self._cancelled_at[str(chat_id)] = time.monotonic()
                return self._friendly_error(error)
        if normalized in {"нет", "отмена", "отменить", "не надо", "no", "n"}:
            self._pending.pop(str(chat_id), None)
            return "Файловая операция отменена."
        return None

    def consume_cancelled_confirmation(self, chat_id: str, command: str) -> str | None:
        key = str(chat_id)
        timestamp = self._cancelled_at.get(key)
        if timestamp is None:
            return None
        if time.monotonic() - timestamp > CONFIRMATION_TTL_SECONDS:
            self._cancelled_at.pop(key, None)
            return None
        normalized = " ".join(str(command or "").lower().replace("ё", "е").split())
        if normalized in {"да", "подтверждаю", "подтвердить", "выполняй", "yes", "y"}:
            self._cancelled_at.pop(key, None)
            return "Файловая операция была отменена или её время истекло. Ничего не выполняется."
        if normalized in {"нет", "отмена", "отменить", "не надо", "no", "n"}:
            self._cancelled_at.pop(key, None)
            return "Файловая операция уже отменена. Ничего не выполняется."
        self._cancelled_at.pop(key, None)
        return None

    # ------------------------------------------------------------------
    # proposals
    # ------------------------------------------------------------------

    def _propose_delete(self, params: dict[str, Any], chat_id: str) -> FileResult:
        target = str(params.get("target") or "").strip()
        info = self.filesystem.info(target)
        recursive = info["type"] == "folder"
        children = 0
        if recursive:
            children = sum(1 for _ in self.filesystem.security.resolve(target, allow_root=False, must_exist=True).iterdir())
        description = f"удалить {('папку' if recursive else 'файл')} «{info['path']}»"
        if recursive:
            description += f" (вложенных объектов: {children})"
        pending = PendingFileAction(
            chat_id=str(chat_id),
            action="delete",
            params={"target": target, "recursive": recursive, "object_type": info["type"]},
            description=description,
            created_at=time.monotonic(),
        )
        self._pending[str(chat_id)] = pending
        return FileResult(
            f"Требуется подтверждение: {description}.\n"
            "Удаление будет перемещением в служебную корзину workspace. "
            "Ответьте «да» или «нет» в течение 2 минут.",
            requires_confirmation=True,
        )

    def _proposal_if_destructive(self, action: str, params: dict[str, Any], chat_id: str) -> FileResult | None:
        target = str(params.get("target") or params.get("source") or "").strip()
        destination = str(params.get("destination") or params.get("new_name") or "").strip()
        if not target:
            raise PathSecurityError("Не указан исходный путь.")
        try:
            source_info = self.filesystem.info(target)
        except FileNotFoundError:
            if action in {"write", "append"}:
                return None
            raise
        if action in {"write", "append", "replace"}:
            description = f"{'дополнить' if action == 'append' else 'заменить текст в' if action == 'replace' else 'перезаписать'} файл «{source_info['path']}»"
            return self._make_pending(action, params, description, chat_id)
        if action in {"copy", "move", "rename"}:
            if not destination:
                raise PathSecurityError("Не указан целевой путь.")
            if action == "rename":
                requested = Path(destination)
                dest_path = (
                    self.filesystem.security.resolve(str(Path(source_info["path"]).parent / requested), allow_root=False)
                    if requested.parent == Path(".")
                    else self.filesystem.security.resolve(destination, allow_root=False)
                )
            else:
                base = self.filesystem.security.resolve(destination, allow_root=False)
                dest_path = base / Path(source_info["path"]).name if base.exists() and base.is_dir() else base
            if dest_path.exists():
                description = f"{'скопировать' if action == 'copy' else 'переместить' if action == 'move' else 'переименовать'} "
                description += f"«{source_info['path']}» с перезаписью «{self.filesystem.security.relative(dest_path)}»"
                params = dict(params)
                params["overwrite"] = True
                return self._make_pending(action, params, description, chat_id)
        return None

    def _make_pending(self, action: str, params: dict[str, Any], description: str, chat_id: str) -> FileResult:
        pending = PendingFileAction(
            chat_id=str(chat_id),
            action=action,
            params=dict(params),
            description=description,
            created_at=time.monotonic(),
        )
        self._pending[str(chat_id)] = pending
        return FileResult(
            f"Требуется подтверждение: {description}.\n"
            "Ответьте «да» или «нет» в течение 2 минут.",
            requires_confirmation=True,
        )

    # ------------------------------------------------------------------
    # execution
    # ------------------------------------------------------------------

    def _run(self, action: str, params: dict[str, Any], *, confirmed: bool) -> str:
        if action == "list":
            data = self.filesystem.list_directory(str(params.get("target") or "."))
            if not data["entries"]:
                return f"Папка «{data['path']}» пуста."
            lines = []
            for item in data["entries"]:
                marker = "📁" if item["type"] == "folder" else "📄"
                size = "" if item["type"] == "folder" else f" · {self.filesystem._size(item['size'])}"
                lines.append(f"{marker} {item['name']}{size} · {self.filesystem._modified(item['modified'])}")
            suffix = f"\n… показано {len(data['entries'])} из {data['total']}" if data["truncated"] else ""
            return f"Содержимое «{data['path']}»:\n" + "\n".join(lines) + suffix
        if action == "read":
            data = self.filesystem.read_text(str(params.get("target") or ""))
            marker = "\n\n… файл показан не полностью (лимит 200 КБ)." if data["truncated"] else ""
            return f"Файл «{data['path']}»:\n\n{data['content']}{marker}"
        if action == "create_dir":
            path = self.filesystem.create_directory(str(params.get("target") or ""))
            return f"Папка создана: {self.filesystem.security.relative(path)}"
        if action == "create_file":
            path = self.filesystem.create_file(str(params.get("target") or ""), str(params.get("content") or ""))
            return f"Файл создан: {self.filesystem.security.relative(path)}"
        if action in {"write", "append", "replace"}:
            if action == "replace":
                path = self.filesystem.replace_text(
                    str(params.get("target") or ""),
                    str(params.get("old") or ""),
                    str(params.get("new") or ""),
                    confirmed=confirmed,
                )
                return f"Текст заменён: {self.filesystem.security.relative(path)}"
            path = self.filesystem.write_text(
                str(params.get("target") or ""),
                str(params.get("content") or ""),
                append=action == "append",
                overwrite=action == "write",
                confirmed=confirmed,
            )
            return f"Файл {'дополнен' if action == 'append' else 'записан'}: {self.filesystem.security.relative(path)}"
        if action == "copy":
            path = self.filesystem.copy(
                str(params.get("source") or params.get("target") or ""),
                str(params.get("destination") or ""),
                overwrite=bool(params.get("overwrite")),
                confirmed=confirmed,
            )
            return f"Скопировано: {self.filesystem.security.relative(path)}"
        if action == "move":
            path = self.filesystem.move(
                str(params.get("source") or params.get("target") or ""),
                str(params.get("destination") or ""),
                overwrite=bool(params.get("overwrite")),
                confirmed=confirmed,
            )
            return f"Перемещено: {self.filesystem.security.relative(path)}"
        if action == "rename":
            path = self.filesystem.rename(
                str(params.get("source") or params.get("target") or ""),
                str(params.get("new_name") or params.get("destination") or ""),
                overwrite=bool(params.get("overwrite")),
                confirmed=confirmed,
            )
            return f"Переименовано: {self.filesystem.security.relative(path)}"
        if action == "delete":
            info = self.filesystem.info(str(params.get("target") or ""))
            expected_type = params.get("object_type")
            if expected_type and info["type"] != expected_type:
                raise ValueError("Тип объекта изменился после запроса; удаление отменено.")
            path = self.filesystem.delete(
                str(params.get("target") or ""),
                recursive=bool(params.get("recursive")),
                confirmed=confirmed,
            )
            return f"{'Папка' if info['type'] == 'folder' else 'Файл'} перемещён в корзину workspace: {self.filesystem.security.relative(path)}"
        if action == "search":
            results = self.filesystem.search(
                pattern=str(params.get("pattern") or ""),
                extension=str(params.get("extension") or ""),
                min_size=int(params.get("min_size") or 0),
                max_size=params.get("max_size"),
                modified_after=params.get("modified_after"),
                max_results=min(int(params.get("max_results") or 100), 200),
            )
            return self._format_search(results)
        if action == "info":
            data = self.filesystem.info(str(params.get("target") or ""))
            return (
                f"{'Папка' if data['type'] == 'folder' else 'Файл'}: {data['path']}\n"
                f"Размер: {self.filesystem._size(data['size'])}\n"
                f"Изменён: {self.filesystem._modified(data['modified'])}"
            )
        if action == "largest":
            return self._format_search(self.filesystem.largest(limit=10))
        return "Файловая операция не поддерживается."

    @staticmethod
    def _format_search(results: list[dict]) -> str:
        if not results:
            return "Ничего не найдено в рабочей папке."
        lines = [
            f"{item['path']} · {FileSystemService._size(item['size'])} · {FileSystemService._modified(item['modified'])}"
            for item in results
        ]
        return "Найденные файлы:\n" + "\n".join(lines)

    @staticmethod
    def _friendly_error(error: Exception) -> str:
        if isinstance(error, PathSecurityError):
            return str(error)
        if isinstance(error, FileNotFoundError):
            return "Файл или папка не найдены."
        if isinstance(error, FileExistsError):
            return "Объект уже существует; перезапись без подтверждения запрещена."
        if isinstance(error, PermissionError):
            return "Недостаточно прав для этой файловой операции."
        if isinstance(error, ValueError):
            return str(error) or "Файловая операция не выполнена."
        if isinstance(error, OSError):
            return f"Файловая операция не выполнена: {error.strerror or error}"
        return "Файловая операция не выполнена."


FILE_OPERATIONS = FileOperationService()
