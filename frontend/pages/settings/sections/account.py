"""Local profile section."""

from __future__ import annotations


def build_account_section(owner, section_page):
    section_page(
        "УЧЁТНАЯ ЗАПИСЬ",
        "Локальный профиль и опциональное подключение Account System.",
        owner.show_user_profile,
        "ОТКРЫТЬ ПРОФИЛЬ",
        fields=(
            ("profile_display_name", "Имя", "Данил"),
            ("profile_username", "Username", "sheff"),
            ("profile_email", "Электронная почта", ""),
            ("profile_age", "Возраст", ""),
            ("profile_address", "Как обращаться", "Данил"),
        ),
        extra_builder=owner._account_section_extra,
    )
