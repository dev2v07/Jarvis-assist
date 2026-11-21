"""Single path-authorisation layer for Jarvis file operations.

The workspace is the only allowed root for FILE 1.0.  Paths are normalised,
resolved (including symlinks/junctions/reparse points) and compared using the
OS path semantics, not string prefixes.  Destructive operations require an
explicit confirmation at the service boundary.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path


class PathSecurityError(ValueError):
    """A path is outside the allowed workspace or is otherwise unsafe."""


class FileConfirmationRequired(PermissionError):
    """The operation needs an explicit, current confirmation."""


class PathSecurity:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _has_parent_reference(value: str) -> bool:
        parts = value.replace("\\", "/").split("/")
        return any(part == ".." for part in parts)

    def _inside(self, candidate: Path) -> bool:
        try:
            root = os.path.normcase(str(self.root))
            value = os.path.normcase(str(candidate))
            return os.path.commonpath([root, value]) == root
        except (ValueError, OSError):
            return False

    def _check_reparse_points(self, candidate: Path) -> None:
        """Reject an existing reparse point whose final target leaves root.

        ``Path.resolve`` already follows links, so the containment check is
        authoritative.  This extra check also catches a link that is itself
        outside the workspace before resolving its target.
        """
        current = candidate
        while True:
            try:
                info = os.lstat(current)
            except OSError:
                info = None
            if info is not None:
                attributes = getattr(info, "st_file_attributes", 0)
                if attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0):
                    if not self._inside(current.resolve()):
                        raise PathSecurityError("Ссылка указывает за пределы рабочей папки.")
            if current == self.root or current.parent == current:
                break
            current = current.parent

    def resolve(self, value: str | Path, *, allow_root: bool = False, must_exist: bool = False) -> Path:
        raw = str(value or "").strip().strip('"').strip("'")
        if not raw:
            raise PathSecurityError("Путь не указан.")
        if "\x00" in raw:
            raise PathSecurityError("Некорректный путь.")
        if self._has_parent_reference(raw):
            raise PathSecurityError("Переход через «..» запрещён.")
        candidate = Path(raw)
        if not candidate.is_absolute():
            candidate = self.root / candidate
        try:
            resolved = candidate.resolve(strict=False)
        except OSError:
            raise PathSecurityError("Не удалось проверить путь.") from None
        if not self._inside(resolved):
            raise PathSecurityError("Операция вне разрешённой рабочей папки запрещена.")
        if resolved == self.root and not allow_root:
            raise PathSecurityError("Нельзя изменять или удалять корневую рабочую папку.")
        self._check_reparse_points(candidate)
        if must_exist and not resolved.exists():
            raise FileNotFoundError(f"Объект не найден: {raw}")
        return resolved

    def relative(self, path: Path) -> str:
        try:
            return str(path.relative_to(self.root))
        except ValueError:
            return str(path)
