"""Local profile section."""

from __future__ import annotations


def build_account_section(owner, section_page):
    section_page(
        "УЧЁТНАЯ ЗАПИСЬ",
        "Профиль и аккаунт jarvis-assist.pro: почта и имя подставляются из входа.",
        owner.show_user_profile,
        "ОТКРЫТЬ ПРОФИЛЬ",
        fields=(
            ("profile_display_name", "Имя", ""),
            ("profile_username", "Username", ""),
            ("profile_email", "Электронная почта", ""),
            ("profile_age", "Возраст", ""),
            ("profile_address", "Как обращаться", ""),
        ),
        extra_builder=owner._account_section_extra,
    )
