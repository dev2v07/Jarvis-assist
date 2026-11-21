"""Privacy and local diagnostics section."""

from __future__ import annotations


def build_privacy_section(owner, section_page):
    section_page(
        "КОНФИДЕНЦИАЛЬНОСТЬ",
        "История чатов и локальная диагностика.",
        fields=(),
        checks=(
            ("history_enabled", "Сохранять историю", True),
            ("analytics_enabled", "Локальная диагностика", True),
        ),
    )
