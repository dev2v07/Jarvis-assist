"""Application path resolution shared by frontend modules."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def resolve_base_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.join(
            getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))),
            "frontend",
        )
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


BASE_DIR = resolve_base_dir()


def resolve_commands_path():
    """Resolve commands.yaml for source and frozen layouts."""
    base = Path(BASE_DIR).parent
    candidates = [
        base / "backend" / "voice_engine" / "commands.yaml",
        base / "backend" / "voice_engine" / "commands.yaml" / "commands.yaml",
        Path(BASE_DIR) / ".." / "backend" / "voice_engine" / "commands.yaml",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[0]
