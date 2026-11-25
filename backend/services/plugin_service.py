"""Jarvis plugins: user command scripts from the ``plugins`` folder.

A plugin is one ``.py`` file in ``<project>/plugins`` (or ``JARVIS_PLUGINS_DIR``)
that defines a module-level ``PLUGIN`` dict::

    PLUGIN = {
        "name": "Монетка",
        "description": "Подбросить монетку",
        "commands": [
            {"patterns": [r"подбрось монетку", r"орел или решка"], "handler": flip},
        ],
    }

``handler(text, match)`` returns the reply text.  Patterns are matched with
``re.fullmatch`` against the normalized phrase, so a plugin never steals an
ordinary conversation.  Plugins can be switched on/off; the state lives in
``<data>/plugins_state.json``.  A broken plugin is reported, never fatal.

Plugins are the user's own local code: Jarvis only loads files from this one
folder, and the UI shows exactly which files are loaded.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _normalize(text: str) -> str:
    value = " ".join(str(text or "").lower().replace("ё", "е").split())
    value = re.sub(r"^(?:джарвис|jarvis)[,.!?;:\s]+", "", value)
    return value.strip(" .!?;")


@dataclass
class PluginCommand:
    patterns: list[re.Pattern]
    handler: Callable[[str, re.Match], str]


@dataclass
class Plugin:
    plugin_id: str
    name: str
    description: str
    path: Path
    enabled: bool = True
    commands: list[PluginCommand] = field(default_factory=list)
    error: str = ""

    def as_dict(self) -> dict:
        return {
            "id": self.plugin_id,
            "name": self.name,
            "description": self.description,
            "file": self.path.name,
            "enabled": self.enabled,
            "commands": sum(len(c.patterns) for c in self.commands),
            "error": self.error,
        }


@dataclass
class PluginReply:
    plugin_id: str
    text: str
    ok: bool = True


class PluginService:
    def __init__(self, plugins_dir: Path | None = None, state_path: Path | None = None) -> None:
        self.plugins_dir = Path(
            plugins_dir or os.environ.get("JARVIS_PLUGINS_DIR") or PROJECT_ROOT / "plugins"
        )
        if state_path is None:
            try:
                from config import DATA_DIR  # type: ignore

                state_path = Path(DATA_DIR) / "plugins_state.json"
            except Exception:
                state_path = PROJECT_ROOT / "data" / "plugins_state.json"
        self.state_path = Path(state_path)
        self._lock = threading.RLock()
        self._plugins: dict[str, Plugin] = {}
        self._loaded_mtimes: dict[str, float] = {}

    # -- state ---------------------------------------------------------------

    def _read_state(self) -> dict:
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write_state(self, state: dict) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.state_path)

    # -- loading -------------------------------------------------------------

    def _load_file(self, path: Path, enabled: bool) -> Plugin:
        plugin_id = path.stem
        plugin = Plugin(plugin_id, plugin_id, "", path, enabled)
        try:
            spec = importlib.util.spec_from_file_location(f"jarvis_plugin_{plugin_id}", path)
            module = importlib.util.module_from_spec(spec)
            assert spec.loader is not None
            spec.loader.exec_module(module)
            meta = getattr(module, "PLUGIN", None)
            if not isinstance(meta, dict):
                raise ValueError("нет словаря PLUGIN")
            plugin.name = str(meta.get("name") or plugin_id)[:80]
            plugin.description = str(meta.get("description") or "")[:240]
            for item in meta.get("commands") or []:
                handler = item.get("handler")
                patterns = [re.compile(str(p), re.IGNORECASE) for p in item.get("patterns") or []]
                if callable(handler) and patterns:
                    plugin.commands.append(PluginCommand(patterns, handler))
            if not plugin.commands:
                raise ValueError("в PLUGIN нет команд")
        except Exception as error:
            plugin.error = f"{type(error).__name__}: {str(error)[:200]}"
            plugin.commands = []
        return plugin

    def reload(self) -> list[Plugin]:
        with self._lock:
            state = self._read_state()
            plugins: dict[str, Plugin] = {}
            if self.plugins_dir.is_dir():
                for path in sorted(self.plugins_dir.glob("*.py")):
                    if path.name.startswith("_"):
                        continue
                    enabled = bool(state.get(path.stem, {}).get("enabled", True))
                    plugins[path.stem] = self._load_file(path, enabled)
                    self._loaded_mtimes[path.stem] = path.stat().st_mtime
            self._plugins = plugins
            return list(plugins.values())

    def _refresh_if_changed(self) -> None:
        current: dict[str, float] = {}
        if self.plugins_dir.is_dir():
            for path in self.plugins_dir.glob("*.py"):
                if not path.name.startswith("_"):
                    current[path.stem] = path.stat().st_mtime
        if current != self._loaded_mtimes:
            self._loaded_mtimes = {}
            self.reload()

    # -- API -----------------------------------------------------------------

    def list_plugins(self) -> list[dict]:
        with self._lock:
            self._refresh_if_changed()
            return [plugin.as_dict() for plugin in self._plugins.values()]

    def set_enabled(self, plugin_id: str, enabled: bool) -> dict | None:
        with self._lock:
            self._refresh_if_changed()
            plugin = self._plugins.get(plugin_id)
            if plugin is None:
                return None
            plugin.enabled = bool(enabled)
            state = self._read_state()
            state.setdefault(plugin_id, {})["enabled"] = plugin.enabled
            self._write_state(state)
            return plugin.as_dict()

    def match(self, text: str):
        normalized = _normalize(text)
        if not normalized:
            return None
        with self._lock:
            self._refresh_if_changed()
            for plugin in self._plugins.values():
                if not plugin.enabled or plugin.error:
                    continue
                for command in plugin.commands:
                    for pattern in command.patterns:
                        found = pattern.fullmatch(normalized)
                        if found:
                            return plugin, command, found
        return None

    def handle(self, text: str) -> PluginReply | None:
        matched = self.match(text)
        if matched is None:
            return None
        plugin, command, found = matched
        try:
            reply = str(command.handler(text, found) or "").strip() or "Готово."
            return PluginReply(plugin.plugin_id, reply[:2000])
        except Exception as error:
            return PluginReply(plugin.plugin_id, f"Плагин «{plugin.name}» завершился с ошибкой: {type(error).__name__}.", ok=False)


PLUGINS = PluginService()
