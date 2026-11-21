"""Canonical local storage contract for Jarvis.

This module describes storage ownership without forcing unrelated databases into
one file.  Application services can depend on this registry while local and
cloud adapters continue to implement their own bounded contexts.
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class StoragePaths:
    """Explicit paths for the currently supported local stores."""

    backend_root: Path
    chat_state: Path
    request_history: Path
    account_state: Path
    filesystem_index: Path

    @classmethod
    def from_backend_root(cls, backend_root: str | Path) -> "StoragePaths":
        root = Path(backend_root).resolve()
        return cls(
            backend_root=root,
            chat_state=root / "data" / "jarvis_state.sqlite3",
            request_history=root / "data" / "jarvis.sqlite3",
            account_state=root / "data" / "account_system" / "account_state.sqlite3",
            filesystem_index=root.parent / "data" / "filesystem_index.db",
        )

    @classmethod
    def from_data_home(cls, data_home: str | Path) -> "StoragePaths":
        """All mutable stores under one user-writable data root."""
        root = Path(data_home).resolve()
        return cls(
            backend_root=root,
            chat_state=root / "jarvis_state.sqlite3",
            request_history=root / "jarvis.sqlite3",
            account_state=root / "account_system" / "account_state.sqlite3",
            filesystem_index=root / "filesystem_index.db",
        )

    def as_dict(self) -> dict[str, str]:
        return {
            "chat_state": str(self.chat_state),
            "request_history": str(self.request_history),
            "account_state": str(self.account_state),
            "filesystem_index": str(self.filesystem_index),
        }

    def existing(self) -> dict[str, Path]:
        return {name: path for name, path in self.as_paths().items() if path.is_file()}

    def as_paths(self) -> dict[str, Path]:
        return {
            "chat_state": self.chat_state,
            "request_history": self.request_history,
            "account_state": self.account_state,
            "filesystem_index": self.filesystem_index,
        }


def resolve_backend_root() -> Path:
    """Resolve the same backend data root from the backend and the GUI process.

    In a PyInstaller one-dir build the backend owns
    ``JarvisAssistant/backend_runtime/_internal``; the GUI executable lives one
    level higher.  Both processes must resolve that exact directory so account
    state, chat state and filesystem indexes cannot split into two stores.
    """
    override = str(os.getenv("JARVIS_BACKEND_ROOT", "") or "").strip()
    if override:
        return Path(override).expanduser()
    if getattr(sys, "frozen", False):
        executable_dir = Path(sys.executable).resolve().parent
        candidates = (
            executable_dir / "backend_runtime" / "_internal",
            executable_dir / "_internal",
            executable_dir / "backend_runtime" / "backend",
            executable_dir / "backend",
            executable_dir,
        )
        for candidate in candidates:
            if (candidate / "voice_engine").is_dir():
                return candidate
        for candidate in candidates:
            if (candidate / "config").is_dir():
                return candidate
        return executable_dir
    return Path(__file__).resolve().parents[1]


def resolve_data_home(backend_root: str | Path | None = None) -> Path:
    """Return the mutable user-data root (outside the rebuildable dist tree)."""
    override = str(os.getenv("JARVIS_DATA_HOME", "") or "").strip()
    if override:
        return Path(override).expanduser()
    if getattr(sys, "frozen", False):
        local_appdata = str(os.getenv("LOCALAPPDATA", "") or "").strip()
        base = Path(local_appdata) if local_appdata else Path.home() / "AppData" / "Local"
        return base / "Jarvis Assistant" / "data"
    root = Path(backend_root) if backend_root is not None else resolve_backend_root()
    return root / "data"


def resolve_storage_paths(backend_root: str | Path | None = None) -> StoragePaths:
    """Resolve stores consistently in source and frozen processes."""
    root = Path(backend_root) if backend_root is not None else resolve_backend_root()
    if getattr(sys, "frozen", False) or str(os.getenv("JARVIS_DATA_HOME", "") or "").strip():
        return StoragePaths.from_data_home(resolve_data_home(root))
    return StoragePaths.from_backend_root(root)


def copy_sqlite_safely(source: str | Path, target: str | Path) -> bool:
    """Copy a SQLite database through the backup API; never overwrite a live target."""
    source_path = Path(source)
    target_path = Path(target)
    if target_path.is_file() and target_path.stat().st_size > 0:
        return False
    if not source_path.is_file():
        return False
    target_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        if source_path.stat().st_size == 0:
            shutil.copy2(source_path, target_path)
            return True
        source_conn = sqlite3.connect(f"file:{source_path.as_posix()}?mode=ro", uri=True, timeout=20)
        target_conn = sqlite3.connect(str(target_path), timeout=20)
        source_conn.backup(target_conn)
        target_conn.close()
        source_conn.close()
        return True
    except Exception:
        try:
            shutil.copy2(source_path, target_path)
            return True
        except OSError:
            return False


def migrate_runtime_data(target_root: str | Path, legacy_roots: list[Path]) -> list[str]:
    """Copy known mutable stores into DATA_HOME once, preserving legacy files."""
    target = Path(target_root)
    migrated: list[str] = []
    for relative in (
        "jarvis_state.sqlite3",
        "jarvis.sqlite3",
        "filesystem_index.db",
        "account_system/account_state.sqlite3",
    ):
        for legacy_root in legacy_roots:
            if copy_sqlite_safely(legacy_root / relative, target / relative):
                migrated.append(relative)
                break
    target_uploads = target / "uploads"
    if not target_uploads.exists():
        for legacy_root in legacy_roots:
            source_uploads = legacy_root / "uploads"
            if source_uploads.is_dir():
                try:
                    shutil.copytree(source_uploads, target_uploads)
                    migrated.append("uploads/")
                except OSError:
                    pass
                break
    return migrated


def migrate_legacy_account_state(account_root: str | Path, candidates: list[Path]) -> Path | None:
    """Copy a legacy account DB into the canonical root once, without overwrite.

    The canonical store wins whenever it already exists.  A timestamped copy of
    the legacy file is kept beside the canonical store before the copy is made.
    """
    root = Path(account_root)
    target = root / "account_state.sqlite3"
    if target.is_file() and target.stat().st_size > 0:
        return None
    for candidate in candidates:
        try:
            if not candidate.is_file() or candidate.stat().st_size == 0:
                continue
            root.mkdir(parents=True, exist_ok=True)
            backup_dir = root / "backups"
            backup_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            shutil.copy2(candidate, backup_dir / f"account_state-pre-canonical-{stamp}.sqlite3")
            shutil.copy2(candidate, target)
            return candidate
        except OSError:
            continue
    return None


def storage_paths_for_backend(backend_root: str | Path) -> StoragePaths:
    """Return the canonical registry for a backend checkout or test fixture."""

    return StoragePaths.from_backend_root(backend_root)
