"""Personalization and memory section."""

from __future__ import annotations


def push_home_address(owner, address: str) -> None:
    """Send the optional home address to the backend (start point for routes)."""

    def done(data):
        found = (data or {}).get("found")
        if not address:
            owner.assistant_label.setText("Домашний адрес очищен: маршруты строятся от города из погоды")
        elif found:
            place = ", ".join(part.strip() for part in str(found).split(",")[:3])
            owner.assistant_label.setText(f"Домашний адрес найден на карте: {place}")
        else:
            owner.assistant_label.setText("Адрес сохранён, но карта его не нашла: уточните город и улицу")

    def failed(_error):
        owner.assistant_label.setText("Не удалось сохранить домашний адрес: backend недоступен")

    owner._run_network_operation("home-address-save", done, failed, payload={"address": address})


def build_personalization_section(owner, section_page):
    section_page(
        "ПЕРСОНАЛИЗАЦИЯ",
        "Инструкции, предпочтительное обращение и локальная память.",
        fields=(
            ("custom_instructions", "Ваши инструкции Jarvis", ""),
            ("preferred_address", "Как обращаться", ""),
            ("home_address", "Домашний адрес (по желанию; от него строятся маршруты, хранится только на этом ПК)", ""),
        ),
        checks=(("memory_enabled", "Использовать память", True),),
        max_width=960,
        min_width=0,
        on_save=lambda values: push_home_address(owner, values.get("home_address", "")),
    )
