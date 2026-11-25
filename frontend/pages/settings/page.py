"""Settings hub: general, account, notifications, IRON, weather, AI, voice,
commands, personalization, privacy, data, chat and history sections."""

from __future__ import annotations

import json
import os
from pathlib import Path

from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *

from app.navigation import CurrentPageStack


def build_settings_page(
    owner,
    history_page,
    container,
    *,
    start_network_operation,
    short_model_list,
    ProviderSwitch,
    AIProviderDialog,
    _ui_trace,
    windows_autostart_enabled,
    resolve_commands_path,
):
    """Build the existing Settings page without moving business logic out of QSettings."""

    settings_page = QWidget()
    settings_page.setObjectName("settingsPage")
    owner.settings_page_widget = settings_page
    settings_layout = QVBoxLayout(settings_page)
    # The header labels end above this body. Leave a readable gap while
    # giving navigation and content the full height and width of the shell.
    settings_layout.setContentsMargins(4, 60, 0, 0)
    settings_layout.setSpacing(14)

    settings_title = QLabel("НАСТРОЙКИ JARVIS")
    settings_title.setObjectName("settingsTitle")
    settings_title.setStyleSheet("font-size: 27px; font-weight: 700;")
    settings_subtitle = QLabel("Внешний вид интерфейса и HUD")
    settings_subtitle.setObjectName("settingsHint")
    settings_hub_hint = QLabel("Выберите раздел ниже — настройки открываются внутри Jarvis и сохраняются сразу.")
    settings_hub_hint.setObjectName("settingsHint")
    # Keep these three labels in the main content host so they can sit on
    # the same upper line as the JARVIS ASSIST logo without changing the
    # width or geometry of the settings cards below.
    owner.settings_title_widget = settings_title
    owner.settings_subtitle_widget = settings_subtitle
    owner.settings_hub_hint_widget = settings_hub_hint
    for header_widget in (settings_title, settings_subtitle, settings_hub_hint):
        header_widget.setParent(container)
        header_widget.hide()
    owner.settings_header_host = container

    settings_body = QHBoxLayout()
    settings_body.setSpacing(14)
    settings_nav = QListWidget()
    settings_nav.setObjectName("settingsNavigation")
    settings_nav.setFixedWidth(240)
    settings_sections = (
        ("ОБЩИЕ", "Общие настройки"),
        ("УЧЁТНАЯ ЗАПИСЬ", "Профиль пользователя"),
        ("УВЕДОМЛЕНИЯ", "Уведомления"),
        ("IRON", "HUD, слои и метрики"),
        ("ПОГОДА", "API и карточка погоды"),
        ("ВИДЖЕТЫ", "Виджеты на рабочем столе"),
        ("AI", "Провайдеры и модели"),
        ("ГОЛОС AI", "Микрофон и голос"),
        ("КОМАНДЫ", "Команды Jarvis"),
        ("ПЕРСОНАЛИЗАЦИЯ", "Инструкции и память"),
        ("ПРИВАТНОСТЬ", "История и обработка данных"),
        ("ДАННЫЕ", "Хранилище и экспорт"),
        ("ЧАТ", "История, вложения и плееры"),
        ("ИСТОРИЯ ЧАТОВ", "Сохранённые диалоги и быстрый переход к ним"),
    )
    for label, _hint in settings_sections:
        settings_nav.addItem(label)
    settings_stack = CurrentPageStack()
    settings_stack.setObjectName("settingsContent")
    # The fixed application shell must own the horizontal constraint.
    # Ignore the widest hidden settings page's size hint so selecting
    # Settings cannot request a 1600 px native window from Qt.
    settings_stack.setMinimumWidth(0)
    settings_stack.setMinimumSize(0, 0)
    settings_stack.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
    settings_scroll = QScrollArea()
    settings_scroll.setObjectName("settingsScroll")
    settings_scroll.setFrameShape(QFrame.Shape.NoFrame)
    settings_scroll.setWidgetResizable(True)
    settings_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    settings_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    settings_scroll.setMinimumSize(0, 0)
    settings_scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
    settings_scroll.setWidget(settings_stack)
    # QScrollArea.setWidget() enables palette-based auto-fill on its child.
    # On Windows that Base color is light, so it covered the entire Glass
    # settings surface even though the root theme stayed dark.
    settings_stack.setAutoFillBackground(False)
    settings_scroll.viewport().setObjectName("settingsScrollViewport")
    settings_scroll.viewport().setAutoFillBackground(False)
    owner.settings_scroll = settings_scroll
    settings_nav.currentRowChanged.connect(settings_stack.setCurrentIndex)
    if os.getenv("JARVIS_UI_TRACE"):
        def trace_settings_layout(row):
            QTimer.singleShot(0, lambda: _ui_trace(
                "settings.layout",
                row=row,
                viewport_height=settings_scroll.viewport().height(),
                stack_height=settings_stack.height(),
                stack_hint_height=settings_stack.sizeHint().height(),
                current_hint_height=settings_stack.currentWidget().sizeHint().height(),
                scroll_max=settings_scroll.verticalScrollBar().maximum(),
            ))
        settings_nav.currentRowChanged.connect(trace_settings_layout)
    def refresh_settings_history(row):
        if row >= 0 and settings_nav.item(row).text().strip() == "ИСТОРИЯ ЧАТОВ":
            owner.load_history_sessions()
    settings_nav.currentRowChanged.connect(refresh_settings_history)
    settings_nav.setCurrentRow(0)
    owner.settings_nav = settings_nav
    settings_body.addWidget(settings_nav)
    settings_body.addWidget(settings_scroll, 1)
    settings_layout.addLayout(settings_body, 1)

    def section_page(title, hint, callback=None, button_text="ОТКРЫТЬ НАСТРОЙКИ", fields=(), checks=(), extra_builder=None, max_width=960, min_width=0, on_save=None):
        page = QFrame()
        page.setObjectName("settingsCard")
        page.setMinimumSize(0, 0)
        page.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        page.setMaximumWidth(max_width)
        if min_width:
            page.setMinimumWidth(min_width)
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(20, 20, 20, 20)
        page_layout.setSpacing(14)
        if not (title == "AI" and extra_builder):
            heading = QLabel(title)
            heading.setObjectName("settingsCardTitle")
            page_layout.addWidget(heading)
            description = QLabel(hint)
            description.setObjectName("settingsHint")
            description.setWordWrap(True)
            page_layout.addWidget(description)
        content_host = QWidget()
        content_host.setObjectName("settingsSectionContent")
        content_host.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        content_layout = QVBoxLayout(content_host)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(14)
        page_layout.addWidget(content_host, 1)
        footer_layout = QHBoxLayout()
        footer_layout.setContentsMargins(0, 0, 0, 0)
        footer_layout.setSpacing(12)
        edits = {}
        for key, label, default in fields:
            if key == "custom_instructions":
                edit = QPlainTextEdit(str(owner.ui_settings.value(key, default)))
                edit.setObjectName("customInstructionsEditor")
                edit.setMinimumHeight(260)
                edit.setMaximumHeight(420)
                edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
                edit.setPlaceholderText("Введите длинную системную инструкцию для Jarvis…")
            else:
                edit = QLineEdit(str(owner.ui_settings.value(key, default)))
            edits[key] = edit
            content_layout.addWidget(QLabel(label))
            content_layout.addWidget(edit)
        checkboxes = {}
        for key, label, default in checks:
            check = QCheckBox(label)
            check.setChecked(owner.ui_settings.value(key, default, type=bool))
            checkboxes[key] = check
            content_layout.addWidget(check)
        if extra_builder:
            extra_builder(content_layout, edits, footer_layout)
        if title not in {"AI", "КОМАНДЫ JARVIS"}:
            # Keep ordinary forms compact at the top while the action row
            # remains anchored at the bottom. Future fields can grow this
            # content naturally instead of inheriting artificial gaps.
            content_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        if fields or checks:
            action = QPushButton("СОХРАНИТЬ")
            action.setObjectName("settingsTileButton")
            def save_section():
                for key, edit in edits.items():
                    value = edit.toPlainText() if hasattr(edit, "toPlainText") else edit.text()
                    owner.ui_settings.setValue(key, value.strip())
                for key, check in checkboxes.items():
                    owner.ui_settings.setValue(key, check.isChecked())
                owner.ui_settings.sync()
                owner.assistant_label.setText(f"Раздел «{title}» сохранён")
                if on_save is not None:
                    on_save({key: (edit.toPlainText() if hasattr(edit, "toPlainText") else edit.text()).strip()
                             for key, edit in edits.items()})
            action.clicked.connect(save_section)
            footer_layout.addWidget(action)
            if callback and not extra_builder:
                quick = QPushButton(button_text)
                quick.setObjectName("settingsTileButton")
                quick.clicked.connect(callback)
                footer_layout.addWidget(quick)
        elif callback and not extra_builder:
            action = QPushButton(button_text)
            action.setObjectName("settingsTileButton")
            action.clicked.connect(callback)
            footer_layout.addWidget(action)
        footer_layout.addStretch(1)
        page_layout.addLayout(footer_layout)
        settings_stack.addWidget(page)
        settings_stack.layout().setAlignment(page, Qt.AlignLeft | Qt.AlignTop)
        return page

    from pages.settings.sections.general import build_general_section

    general_page = build_general_section(owner, windows_autostart_enabled)
    settings_stack.addWidget(general_page)
    settings_stack.layout().setAlignment(general_page, Qt.AlignLeft | Qt.AlignTop)

    from pages.settings.sections.account import build_account_section
    from pages.settings.sections.notifications import build_notifications_section

    build_account_section(owner, section_page)
    build_notifications_section(owner, section_page)
    from pages.settings.sections.iron import build_iron_section

    build_iron_section(owner, section_page)
    from pages.settings.sections.weather import build_weather_section

    build_weather_section(owner, section_page)
    from pages.settings.sections.widgets import build_widgets_section

    build_widgets_section(owner, section_page)
    from pages.settings.sections.ai import build_ai_section

    ai_page = build_ai_section(
        owner,
        start_network_operation=start_network_operation,
        short_model_list=short_model_list,
        ProviderSwitch=ProviderSwitch,
        AIProviderDialog=AIProviderDialog,
        _ui_trace=_ui_trace,
    )
    settings_stack.addWidget(ai_page)
    settings_stack.layout().setAlignment(ai_page, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)

    from pages.settings.sections.voice import build_voice_section

    voice_page = build_voice_section(owner)
    settings_stack.addWidget(voice_page)
    settings_stack.layout().setAlignment(voice_page, Qt.AlignLeft | Qt.AlignTop)

    from pages.settings.sections.commands import build_commands_section

    build_commands_section(owner, section_page, resolve_commands_path)
    from pages.settings.sections.personalization import build_personalization_section
    from pages.settings.sections.privacy import build_privacy_section

    build_personalization_section(owner, section_page)
    build_privacy_section(owner, section_page)
    from pages.settings.sections.data import build_data_section

    build_data_section(owner, section_page)
    from pages.settings.sections.chat import build_chat_section

    build_chat_section(owner, section_page)
    settings_stack.addWidget(history_page)
    return settings_page, settings_nav, settings_stack, settings_scroll
