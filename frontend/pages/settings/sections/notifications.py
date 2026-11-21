"""Notification preferences section."""

from __future__ import annotations


def build_notifications_section(owner, section_page):
    section_page(
        "УВЕДОМЛЕНИЯ",
        "Поведение стартовой диагностики и уведомлений ответов.",
        fields=(),
        checks=(
            ("notify_startup", "Показывать уведомления запуска", True),
            ("notify_chat", "Уведомления новых ответов", True),
        ),
    )
