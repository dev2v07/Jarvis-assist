"""Personalization and memory section."""

from __future__ import annotations


def build_personalization_section(owner, section_page):
    section_page(
        "ПЕРСОНАЛИЗАЦИЯ",
        "Инструкции, предпочтительное обращение и локальная память.",
        fields=(
            ("custom_instructions", "Ваши инструкции Jarvis", ""),
            ("preferred_address", "Как обращаться", "Данил"),
        ),
        checks=(("memory_enabled", "Использовать память", True),),
        max_width=960,
        min_width=0,
    )
