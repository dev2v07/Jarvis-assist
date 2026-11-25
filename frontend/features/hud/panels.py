"""HUD panel geometry and IRON assignment constants."""

from __future__ import annotations

TECH_ACTION_BUTTONS = {
    "COMP": (137, 227),
    "DOCS": (124, 281),
    "CTRL": (124, 340),
    "DESK": (127, 393),
    "XPLR": (536, 233),
    "CHRM": (556, 288),
    "GAME": (560, 348),
    "CFG": (545, 399),
}

# Factory layout = the owner's accepted widget-mode calibration (24.11.2026).
# A fresh install has no saved calibration, so these values are what every
# customer sees; the arcs follow the HUD ring.
HUD_TOP_PANEL_BUTTONS = {
    "CHAT": (249, 140),
    "AGENTS": (302, 128),
    "FUNCTION": (351, 129),
    "HISTORY": (411, 143),
}

HUD_BOTTOM_PANEL_BUTTONS = {
    "PROV": (233, 529),
    "MOD": (282, 551),
    "VID": (339, 560),
    "SET": (393, 552),
    "OUT": (444, 535),
}

HUD_PANEL_DEFAULT_ANGLES = {
    "CHAT": -22.0,
    "AGENTS": -4.0,
    "FUNCTION": 8.0,
    "HISTORY": 22.0,
}

HUD_TOP_PANEL_FONT_SIZES = {
    "CHAT": 8,
    "AGENTS": 8,
    "FUNCTION": 7,
    "HISTORY": 8,
}

WIDGET_ACTION_OPTIONS = [
    "CHAT", "AGENTS", "FUNCTION", "HISTORY", "PROV", "MOD", "VID", "SET", "OUT",
]
PANEL_ASSIGNMENT_KEYS = list(HUD_TOP_PANEL_BUTTONS) + list(HUD_BOTTOM_PANEL_BUTTONS) + list(TECH_ACTION_BUTTONS)
PANEL_ASSIGNMENT_OPTIONS = WIDGET_ACTION_OPTIONS + list(TECH_ACTION_BUTTONS) + ["CUSTOM"]

TIME_FORMAT_OPTIONS = (
    ("24 часа — 14:30", "%H:%M"),
    ("24 часа с секундами — 14:30:25", "%H:%M:%S"),
    ("12 часов — 02:30 PM", "%I:%M %p"),
)
DATE_FORMAT_OPTIONS = (
    ("TECH-A — 25TH OCT", "ORDINAL"),
    ("25 OCT 2026", "%d %b %Y"),
    ("25.10.2026", "%d.%m.%Y"),
    ("2026-10-25", "%Y-%m-%d"),
)
