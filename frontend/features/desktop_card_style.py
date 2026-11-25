"""One visual style for every Jarvis desktop widget.

Black glass, 14 px radius, thin accent border, a small uppercase accent
header and white body text — the same tokens for the weather card, the
voice status window and all cards in ``features/desktop_widgets.py``.
"""

from __future__ import annotations

from PySide6.QtGui import QColor

RADIUS = 14
WIDTH = 220
FONT = "'Segoe UI'"
TEXT = "#ffffff"
MUTED = "#9fb3c2"


def glass_background(opacity: int = 100) -> str:
    alpha = round(232 * max(0, min(100, int(opacity))) / 100)
    soft = round(240 * max(0, min(100, int(opacity))) / 100)
    return (
        "qlineargradient(x1:0,y1:0,x2:1,y2:1,"
        f"stop:0 rgba(16,19,25,{alpha}),stop:0.5 rgba(8,10,14,{soft}),stop:1 rgba(20,24,30,{alpha}))"
    )


def border_color(accent: str) -> str:
    color = QColor(accent)
    if not color.isValid():
        color = QColor("#00aaff")
    return f"rgba({color.red()},{color.green()},{color.blue()},150)"


def card_frame_stylesheet(selector: str, accent: str, opacity: int = 100) -> str:
    return (
        f"{selector} {{ background: {glass_background(opacity)}; border: 1px solid {border_color(accent)};"
        f" border-radius: {RADIUS}px; }}"
    )


def header_stylesheet(accent: str) -> str:
    return (
        f"QLabel {{ color: {accent}; background: transparent; border: none; font-family: {FONT};"
        " font-size: 10px; font-weight: 700; letter-spacing: 2px; padding: 0px; }"
    )


def body_stylesheet() -> str:
    return (
        f"QLabel {{ color: {TEXT}; background: transparent; border: none; font-family: {FONT};"
        " font-size: 13px; padding: 0px; }"
    )
