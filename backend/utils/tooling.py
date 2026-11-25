from __future__ import annotations
import hashlib
import json
import shutil
import sqlite3
import tempfile
import threading
import zipfile
from datetime import datetime
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import psutil

from config import WORKSPACE_DIR


def ensure_workspace(path: str | Path = '.') -> Path:
    root = WORKSPACE_DIR.resolve()
    candidate = (root / Path(path)).resolve() if not Path(path).is_absolute() else Path(path).resolve()
    if root not in candidate.parents and candidate != root:
        raise ValueError('Операция вне разрешённого workspace запрещена')
    return candidate


def list_files_safe(directory: str = '.') -> str:
    try:
        path = ensure_workspace(directory)
    except ValueError as e:
        return f'Ошибка: {e}'
    if not path.exists():
        return 'Каталог не найден.'
    return '\n'.join(sorted(item.name for item in path.iterdir())) or 'Пусто.'


def read_file_safe(path: str) -> str:
    try:
        safe_path = ensure_workspace(path)
        return safe_path.read_text(encoding='utf-8')
    except Exception as e:
        return f'Ошибка: {e}'


def write_file_safe(path: str, content: str) -> str:
    try:
        p = ensure_workspace(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding='utf-8')
        return f'Файл сохранён: {p}'
    except Exception as e:
        return f'Ошибка: {e}'


def monitor_performance() -> dict:
    ram = psutil.virtual_memory()
    return {
        'cpu_percent': psutil.cpu_percent(interval=0.5),
        'ram_percent': ram.percent,
        'ram_used_mb': round(ram.used / 1024 / 1024, 1),
        'disk_percent': psutil.disk_usage('/').percent,
    }


SQLITE_SUFFIXES = {".sqlite3", ".sqlite", ".db"}
SQLITE_SIDECARS = ("-wal", "-shm", "-journal")
BACKUP_MANIFEST = "BACKUP_MANIFEST.json"
_BACKUP_LOCK = threading.Lock()


def _is_sqlite_file(path: Path) -> bool:
    if path.suffix.lower() not in SQLITE_SUFFIXES or not path.is_file():
        return False
    try:
        with path.open("rb") as handle:
            return handle.read(16) == b"SQLite format 3\x00"
    except OSError:
        return False


def _snapshot_sqlite(source: Path, target: Path) -> str:
    """Consistent copy through the SQLite backup API (includes WAL content).

    ``shutil.copy2`` of a WAL-mode database silently drops every transaction
    that still lives in ``-wal`` (A24-013).  The copy is verified with
    ``PRAGMA integrity_check`` before it is archived.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        target.unlink()
    src = sqlite3.connect(f"file:{source.as_posix()}?mode=ro", uri=True, timeout=30)
    try:
        dst = sqlite3.connect(str(target), timeout=30)
        try:
            src.backup(dst)
            dst.execute("PRAGMA journal_mode=DELETE")
            result = dst.execute("PRAGMA integrity_check").fetchone()[0]
        finally:
            dst.close()
    finally:
        src.close()
    if result != "ok":
        raise RuntimeError(f"integrity_check failed for {source.name}: {result}")
    return result


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _copy_source(src_path: Path, dst: Path, sqlite_checks: dict[str, str]) -> None:
    if src_path.is_dir():
        shutil.copytree(
            src_path,
            dst,
            dirs_exist_ok=True,
            ignore=lambda _d, names: [n for n in names if n.endswith(SQLITE_SIDECARS)],
        )
        for copied in dst.rglob("*"):
            original = src_path / copied.relative_to(dst)
            if _is_sqlite_file(original):
                sqlite_checks[str(copied)] = _snapshot_sqlite(original, copied)
    elif _is_sqlite_file(src_path):
        sqlite_checks[str(dst)] = _snapshot_sqlite(src_path, dst)
    else:
        shutil.copy2(src_path, dst)


def backup_data(source_dirs: list[str], backup_root: str, include_ui_settings: bool = False) -> str:
    """Create one verified zip backup and return its path.

    * SQLite stores go through the backup API and are integrity-checked.
    * The archive carries a SHA-256 manifest and is re-read before it is
      published under its final name (no half-written ``.zip``).
    * Concurrent runs are serialized and never share a staging directory.
    * Existing backups are never modified or deleted.
    * ``include_ui_settings`` adds a DPAPI-encrypted snapshot of the desktop
      UI settings (QSettings: widget calibration, profile, avatar…).
    """
    with _BACKUP_LOCK:
        root = Path(backup_root)
        root.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
        name = timestamp
        suffix = 1
        while (root / f"{name}.zip").exists() or (root / name).exists():
            suffix += 1
            name = f"{timestamp}_{suffix}"
        staging = root / f".staging-{name}"
        backup_dir = staging / name
        backup_dir.mkdir(parents=True, exist_ok=False)
        archive_path = root / f"{name}.zip"
        partial_path = root / f".{name}.zip.partial"
        sqlite_checks: dict[str, str] = {}
        try:
            for src in source_dirs:
                src_path = Path(src)
                if src_path.exists():
                    _copy_source(src_path, backup_dir / src_path.name, sqlite_checks)
            if include_ui_settings:
                from utils.ui_settings_backup import EXPORT_NAME, export_encrypted

                blob = export_encrypted()
                if blob:
                    (backup_dir / EXPORT_NAME).write_bytes(blob)
            files = sorted(p for p in backup_dir.rglob('*') if p.is_file())
            manifest = {
                "format": 1,
                "created_at": datetime.now().isoformat(timespec="seconds"),
                "sources": [str(Path(s).name) for s in source_dirs if Path(s).exists()],
                "files": {
                    p.relative_to(staging).as_posix(): {"sha256": _sha256(p), "size": p.stat().st_size}
                    for p in files
                },
                "sqlite_integrity": {
                    Path(k).relative_to(staging).as_posix(): v for k, v in sqlite_checks.items()
                },
            }
            with zipfile.ZipFile(partial_path, 'w', zipfile.ZIP_DEFLATED) as zf:
                for file in files:
                    zf.write(file, file.relative_to(staging))
                zf.writestr(BACKUP_MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=1))
            verify_backup(partial_path)
            partial_path.replace(archive_path)
        except BaseException:
            if partial_path.exists():
                partial_path.unlink()
            raise
        finally:
            # Only this run's own staging copy is removed; the verified zip is
            # the backup.  Earlier runs left a duplicate directory per zip.
            shutil.rmtree(staging, ignore_errors=True)
        return str(archive_path)


def verify_backup(archive: str | Path) -> dict:
    """Check a backup archive before any restore: zip CRC, manifest hashes, SQLite.

    Raises ``RuntimeError`` on the first problem; returns the manifest.
    Archives created before the manifest existed are reported as legacy.
    """
    archive = Path(archive)
    with zipfile.ZipFile(archive) as zf:
        bad = zf.testzip()
        if bad is not None:
            raise RuntimeError(f"corrupted entry in backup: {bad}")
        if BACKUP_MANIFEST not in zf.namelist():
            return {"format": 0, "legacy": True, "files": {}}
        manifest = json.loads(zf.read(BACKUP_MANIFEST).decode("utf-8"))
        for name, meta in manifest.get("files", {}).items():
            digest = hashlib.sha256(zf.read(name)).hexdigest()
            if digest != meta.get("sha256"):
                raise RuntimeError(f"checksum mismatch in backup: {name}")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            for name in manifest.get("sqlite_integrity", {}):
                target = Path(tmp) / Path(name).name
                target.write_bytes(zf.read(name))
                conn = sqlite3.connect(str(target))
                try:
                    result = conn.execute("PRAGMA integrity_check").fetchone()[0]
                finally:
                    conn.close()
                if result != "ok":
                    raise RuntimeError(f"SQLite integrity failed in backup: {name}")
    return manifest


def newest_backup_time(backup_root: str | Path) -> float | None:
    """Modification time of the newest finished ``*.zip`` backup, if any."""
    root = Path(backup_root)
    if not root.exists():
        return None
    times = [p.stat().st_mtime for p in root.glob('*.zip') if not p.name.startswith('.')]
    return max(times) if times else None


def list_backups(backup_root: str) -> list[str]:
    root = Path(backup_root)
    if not root.exists():
        return []
    return sorted([p.name for p in root.glob('*.zip')], reverse=True)


def create_chart_from_csv(csv_path: str, x_col: str, y_col: str, output_path: str) -> str:
    df = pd.read_csv(csv_path)
    plt.figure()
    plt.plot(df[x_col], df[y_col])
    plt.tight_layout()
    plt.savefig(output_path)
    return output_path
