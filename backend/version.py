"""Single source of the Jarvis application version and "What's new" notes.

packaging/build_windows.ps1 reads APP_VERSION from this file and passes it
to the Inno Setup installer, so the window title, the About/What's new
dialog and the installer report the same number.
"""

from __future__ import annotations

APP_VERSION = "0.3.0"

# Newest first.  Short, user-facing Russian lines shown in "Что нового".
RELEASE_NOTES: list[dict] = [
    {
        "version": "0.3.0",
        "title": "Подготовка к выпуску Jarvis Lite",
        "items": [
            "Редакции Lite и PRO: функции PRO в Lite отмечены замком.",
            "Активация по ключу из письма после покупки, без интернета.",
            "Лёгкая локальная модель по умолчанию для слабых ПК.",
            "Мастер первого запуска: микрофон, первое «Jarvis», ключ, автозапуск.",
            "Номер версии и окно «Что нового».",
        ],
    },
]


def release_notes(limit: int = 5) -> list[dict]:
    return [dict(entry) for entry in RELEASE_NOTES[: max(1, int(limit))]]
