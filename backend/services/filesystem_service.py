"""Local, safe folder/file search for Jarvis voice commands."""

from __future__ import annotations

import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import time
from pathlib import Path

from services.path_security import FileConfirmationRequired, PathSecurity, PathSecurityError


class AmbiguousPathError(RuntimeError):
    def __init__(self, query: str, candidates: list[Path]):
        self.query = query
        self.candidates = candidates
        super().__init__(f"Несколько совпадений для: {query}")


class FileSystemService:
    EXCLUDED = {"$Recycle.Bin", "System Volume Information", "Windows", "node_modules", ".git", "__pycache__"}
    ALIASES = {
        "документы": "Documents", "мои документы": "Documents", "загрузки": "Downloads",
        "рабочий стол": "Desktop", "музыка": "Music", "видео": "Videos",
        "изображения": "Pictures", "проекты": "C:\\projects", "мой компьютер": "ThisPC",
    }

    def __init__(self, project_dir: Path, workspace_dir: Path | None = None, db_path: Path | None = None):
        self.project_dir = Path(project_dir)
        self.workspace_dir = Path(workspace_dir or (self.project_dir / "workspace")).resolve()
        self.security = PathSecurity(self.workspace_dir)
        self.db_path = Path(db_path) if db_path is not None else (self.project_dir.parent / "data" / "filesystem_index.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS filesystem_index (
                name TEXT NOT NULL, path TEXT PRIMARY KEY, drive TEXT, object_type TEXT,
                last_seen REAL NOT NULL, last_opened REAL
            )""")

    def _connect(self):
        db = sqlite3.connect(self.db_path, timeout=3)
        db.execute("PRAGMA journal_mode=WAL")
        return db

    def roots(self) -> list[Path]:
        user = Path.home()
        roots = [user / name for name in ("Documents", "Downloads", "Desktop", "Music", "Videos", "Pictures")]
        roots += [self.project_dir.parent, Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu"]
        return [root for root in roots if root.is_dir()]

    def index_path(self, path: Path) -> None:
        path = path.resolve()
        with self._connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO filesystem_index(name,path,drive,object_type,last_seen,last_opened) VALUES(?,?,?,?,?,COALESCE((SELECT last_opened FROM filesystem_index WHERE path=?),NULL))",
                (path.name, str(path), path.drive, "folder" if path.is_dir() else "file", time.time(), str(path)),
            )

    def scan(self, roots: list[Path] | None = None, max_entries: int = 30000) -> int:
        count = 0
        rows = []
        for root in roots or self.roots():
            if not root.is_dir():
                continue
            for current, dirs, files in os.walk(root, topdown=True):
                dirs[:] = [item for item in dirs if item not in self.EXCLUDED and not item.startswith(".")]
                for name in dirs:
                    path = Path(current) / name
                    rows.append((name, str(path), path.drive, "folder", time.time()))
                    count += 1
                    if len(rows) >= 500:
                        with self._connect() as db:
                            db.executemany(
                                "INSERT OR REPLACE INTO filesystem_index(name,path,drive,object_type,last_seen) VALUES(?,?,?,?,?)",
                                rows,
                            )
                        rows.clear()
                    if count >= max_entries:
                        break
                if count >= max_entries:
                    break
            if count >= max_entries:
                break
        if rows:
            with self._connect() as db:
                db.executemany(
                    "INSERT OR REPLACE INTO filesystem_index(name,path,drive,object_type,last_seen) VALUES(?,?,?,?,?)",
                    rows,
                )
        return count

    def _search_db(self, query: str, folders_only: bool = True) -> list[Path]:
        query = " ".join(query.lower().split())
        with self._connect() as db:
            rows = db.execute(
                "SELECT path FROM filesystem_index WHERE lower(name) LIKE ? AND (?=0 OR object_type='folder') ORDER BY length(path)",
                (f"%{query}%", int(folders_only)),
            ).fetchall()
        return [Path(row[0]) for row in rows if Path(row[0]).exists()]

    def find_folder(self, query: str) -> list[Path]:
        query = " ".join(query.lower().replace("папку", "").replace("каталог", "").split()).strip()
        alias = self.ALIASES.get(query)
        if alias == "ThisPC":
            return [Path("\\")]  # Explorer handles this special shell location.
        if alias:
            known = Path.home() / alias if ":\\" not in alias else Path(alias)
            if known.is_dir():
                self.index_path(known)
                return [known]
        matches = self._search_db(query)
        if not matches:
            self.scan(max_entries=12000)
            matches = self._search_db(query)
        return matches[:10]

    def open_folder(self, query: str) -> Path:
        matches = self.find_folder(query)
        if not matches:
            raise FileNotFoundError(f"Папка не найдена: {query}")
        if len(matches) > 1:
            raise AmbiguousPathError(query, matches[:5])
        path = matches[0]
        if str(path) == "\\":
            subprocess.Popen(["explorer.exe", "shell:MyComputerFolder"])
        else:
            os.startfile(str(path))
            with self._connect() as db:
                db.execute("UPDATE filesystem_index SET last_opened=? WHERE path=?", (time.time(), str(path)))
        return path

    # ------------------------------------------------------------------
    # FILE 1.0: all operations below use the single PathSecurity layer.
    # ------------------------------------------------------------------

    def _safe(self, value: str | Path, *, allow_root: bool = True, must_exist: bool = False) -> Path:
        return self.security.resolve(value, allow_root=allow_root, must_exist=must_exist)

    def _relative(self, path: Path) -> str:
        return self.security.relative(path)

    @staticmethod
    def _size(value: int) -> str:
        if value < 1024:
            return f"{value} Б"
        if value < 1024 ** 2:
            return f"{value / 1024:.1f} КБ"
        if value < 1024 ** 3:
            return f"{value / (1024 ** 2):.1f} МБ"
        return f"{value / (1024 ** 3):.2f} ГБ"

    @staticmethod
    def _modified(timestamp: float) -> str:
        return time.strftime("%d.%m.%Y %H:%M", time.localtime(timestamp))

    def list_directory(self, target: str = ".") -> dict:
        path = self._safe(target, allow_root=True, must_exist=True)
        if not path.is_dir():
            raise NotADirectoryError("Указанный объект не является папкой.")
        entries = []
        for item in path.iterdir():
            if item.name == ".trash":
                continue
            try:
                info = item.stat()
            except OSError:
                continue
            entries.append({
                "name": item.name,
                "type": "folder" if item.is_dir() else "file",
                "size": info.st_size,
                "modified": info.st_mtime,
            })
        entries.sort(key=lambda item: (item["type"] != "folder", item["name"].lower()))
        total = len(entries)
        return {
            "path": self._relative(path) or ".",
            "entries": entries[:500],
            "total": total,
            "truncated": total > 500,
        }

    def read_text(self, target: str, *, max_bytes: int = 200_000) -> dict:
        path = self._safe(target, allow_root=False, must_exist=True)
        if not path.is_file():
            raise IsADirectoryError("Указанный объект не является файлом.")
        size = path.stat().st_size
        with path.open("rb") as handle:
            raw = handle.read(max_bytes + 1)
        binary = b"\x00" in raw[:8192]
        if not binary:
            sample = raw[:8192]
            controls = sum(1 for byte in sample if byte < 9 or 13 < byte < 32)
            binary = bool(sample) and controls / len(sample) > 0.05
        if binary:
            raise ValueError("Файл выглядит бинарным; чтение как текста отменено.")
        truncated = len(raw) > max_bytes
        if truncated:
            raw = raw[:max_bytes]
        text = None
        for encoding in ("utf-8-sig", "utf-8", "cp1251"):
            try:
                text = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            text = raw.decode("utf-8", errors="replace")
        text = self._redact(text, path.name)
        return {
            "path": self._relative(path),
            "content": text,
            "size": size,
            "truncated": truncated,
        }

    def create_directory(self, target: str) -> Path:
        path = self._safe(target, allow_root=False)
        if path.exists():
            raise FileExistsError(f"Объект уже существует: {self._relative(path)}")
        path.mkdir(parents=True, exist_ok=False)
        return path

    def create_file(self, target: str, content: str = "") -> Path:
        path = self._safe(target, allow_root=False)
        if path.exists():
            raise FileExistsError(f"Файл уже существует: {self._relative(path)}")
        path.parent.mkdir(parents=True, exist_ok=True)
        self._atomic_write(path, content)
        return path

    def write_text(
        self,
        target: str,
        content: str,
        *,
        append: bool = False,
        overwrite: bool = False,
        confirmed: bool = False,
    ) -> Path:
        path = self._safe(target, allow_root=False)
        exists = path.exists()
        if exists and path.is_dir():
            raise IsADirectoryError("Нельзя записывать данные в папку.")
        if exists and not append and not overwrite:
            raise FileExistsError("Файл уже существует; перезапись требует подтверждения.")
        if exists and (append or overwrite) and not confirmed:
            raise FileConfirmationRequired("Изменение существующего файла требует подтверждения.")
        if append and exists:
            content = self._read_raw(path) + content
        path.parent.mkdir(parents=True, exist_ok=True)
        self._atomic_write(path, content)
        return path

    def replace_text(self, target: str, old: str, new: str, *, confirmed: bool = False) -> Path:
        if not confirmed:
            raise FileConfirmationRequired("Замена текста в существующем файле требует подтверждения.")
        if not old:
            raise ValueError("Не указан текст для замены.")
        path = self._safe(target, allow_root=False, must_exist=True)
        if not path.is_file():
            raise IsADirectoryError("Указанный объект не является файлом.")
        content = self._read_raw(path)
        if old not in content:
            raise ValueError("Искомый текст в файле не найден.")
        self._atomic_write(path, content.replace(old, new, 1))
        return path

    def copy(self, source: str, destination: str, *, overwrite: bool = False, confirmed: bool = False) -> Path:
        src = self._safe(source, allow_root=False, must_exist=True)
        dest_base = self._safe(destination, allow_root=False)
        target = dest_base / src.name if dest_base.exists() and dest_base.is_dir() else dest_base
        target = self._safe(str(target), allow_root=False)
        if src.is_dir() and (target == src or target.is_relative_to(src)):
            raise ValueError("Нельзя копировать папку внутрь самой себя.")
        if target.exists():
            if not overwrite:
                raise FileExistsError(f"Цель уже существует: {self._relative(target)}")
            if not confirmed:
                raise FileConfirmationRequired("Перезапись цели требует подтверждения.")
            if target.is_dir():
                shutil.rmtree(target)
            else:
                target.unlink()
        target.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            shutil.copytree(src, target, dirs_exist_ok=False)
        else:
            shutil.copy2(src, target)
        return target

    def move(self, source: str, destination: str, *, overwrite: bool = False, confirmed: bool = False) -> Path:
        src = self._safe(source, allow_root=False, must_exist=True)
        dest_base = self._safe(destination, allow_root=False)
        target = dest_base / src.name if dest_base.exists() and dest_base.is_dir() else dest_base
        target = self._safe(str(target), allow_root=False)
        if src.is_dir() and (target == src or target.is_relative_to(src)):
            raise ValueError("Нельзя перемещать папку внутрь самой себя.")
        if target.exists():
            if not overwrite:
                raise FileExistsError(f"Цель уже существует: {self._relative(target)}")
            if not confirmed:
                raise FileConfirmationRequired("Перезапись цели требует подтверждения.")
            if target.is_dir():
                shutil.rmtree(target)
            else:
                target.unlink()
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(target))
        return target

    def rename(self, source: str, new_name: str, *, overwrite: bool = False, confirmed: bool = False) -> Path:
        src = self._safe(source, allow_root=False, must_exist=True)
        raw_name = str(new_name).strip()
        if not raw_name:
            raise ValueError("Недопустимое новое имя.")
        requested = Path(raw_name)
        if requested.name in {"", ".", ".."}:
            raise ValueError("Недопустимое новое имя.")
        target = self._safe(str(src.parent / requested), allow_root=False) if requested.parent == Path(".") else self._safe(raw_name, allow_root=False)
        if target.exists() and target != src:
            if not overwrite:
                raise FileExistsError(f"Цель уже существует: {self._relative(target)}")
            if not confirmed:
                raise FileConfirmationRequired("Перезапись цели требует подтверждения.")
            if target.is_dir():
                shutil.rmtree(target)
            else:
                target.unlink()
        src.rename(target)
        return target

    def delete(self, target: str, *, recursive: bool = False, confirmed: bool = False) -> Path:
        if not confirmed:
            raise FileConfirmationRequired("Удаление требует подтверждения.")
        path = self._safe(target, allow_root=False, must_exist=True)
        if path.name == ".trash":
            raise PathSecurityError("Удаление служебной корзины запрещено.")
        if path.is_dir():
            children = sum(1 for _ in path.iterdir())
            if children and not recursive:
                raise ValueError("Папка не пуста; требуется явное рекурсивное удаление.")
        # Revalidate immediately before the destructive filesystem call.
        path = self._safe(str(path), allow_root=False, must_exist=True)
        trash = self.workspace_dir / ".trash"
        trash.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        destination = trash / f"{stamp}_{path.name}"
        counter = 1
        while destination.exists():
            counter += 1
            destination = trash / f"{stamp}_{counter}_{path.name}"
        shutil.move(str(path), str(destination))
        return destination

    def info(self, target: str) -> dict:
        path = self._safe(target, allow_root=False, must_exist=True)
        stat = path.stat()
        return {
            "path": self._relative(path),
            "name": path.name,
            "type": "folder" if path.is_dir() else "file",
            "size": stat.st_size,
            "modified": stat.st_mtime,
        }

    def search(
        self,
        *,
        pattern: str = "",
        extension: str = "",
        min_size: int = 0,
        max_size: int | None = None,
        modified_after: float | None = None,
        max_results: int = 100,
        max_depth: int = 6,
        largest: bool = False,
    ) -> list[dict]:
        root = self._safe(".", allow_root=True, must_exist=True)
        pattern = pattern.strip().lower()
        extension = extension.strip().lower().lstrip(".")
        results = []
        root_depth = len(root.parts)
        stack = [root]
        scanned = 0
        while stack and len(results) < max_results and scanned < 50_000:
            current = stack.pop()
            if len(current.parts) - root_depth >= max_depth:
                continue
            try:
                entries = list(os.scandir(current))
            except OSError:
                continue
            for entry in entries:
                scanned += 1
                if entry.name == ".trash" or entry.is_symlink():
                    continue
                try:
                    is_dir = entry.is_dir(follow_symlinks=False)
                    stat = entry.stat(follow_symlinks=False)
                except OSError:
                    continue
                if is_dir:
                    stack.append(Path(entry.path))
                    continue
                if pattern and pattern not in entry.name.lower():
                    continue
                if extension and not entry.name.lower().endswith(f".{extension}"):
                    continue
                if stat.st_size < min_size:
                    continue
                if max_size is not None and stat.st_size > max_size:
                    continue
                if modified_after is not None and stat.st_mtime < modified_after:
                    continue
                results.append({
                    "name": entry.name,
                    "path": self._relative(Path(entry.path)),
                    "size": stat.st_size,
                    "modified": stat.st_mtime,
                })
                if len(results) >= max_results:
                    break
        if largest:
            results.sort(key=lambda item: item["size"], reverse=True)
        else:
            results.sort(key=lambda item: item["modified"], reverse=True)
        return results

    def largest(self, *, limit: int = 10) -> list[dict]:
        return self.search(largest=True, max_results=limit, max_depth=6)

    def _read_raw(self, path: Path) -> str:
        raw = path.read_bytes()
        for encoding in ("utf-8-sig", "utf-8", "cp1251"):
            try:
                return raw.decode(encoding)
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", errors="replace")

    def _atomic_write(self, path: Path, content: str) -> None:
        handle = tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=str(path.parent),
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        )
        temp_name = handle.name
        try:
            with handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, path)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)

    @staticmethod
    def _redact(text: str, filename: str) -> str:
        lower = filename.lower()
        if not (lower.endswith((".env", ".json", ".yaml", ".yml", ".ini", ".toml")) or "config" in lower):
            return text
        text = re.sub(
            r'(?im)^(\s*[A-Z0-9_]*(?:TOKEN|SECRET|PASSWORD|API_KEY|KEY)\s*[:=]\s*).+$',
            r"\1***",
            text,
        )
        text = re.sub(
            r'("([^"]*(?:token|secret|password|api_key|key)[^"]*)"\s*:\s*)"[^"]*"',
            r'\1"***"',
            text,
            flags=re.IGNORECASE,
        )
        return text
