"""Settings section."""
from __future__ import annotations

import json
import os
from pathlib import Path

from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *


def build_chat_section(owner, section_page):
    def chat_inline(layout, edits, actions):
        checks = []
        for key, label, fallback in (("chat_incoming_acrylic", "Стеклянные входящие сообщения", False), ("chat_outgoing_acrylic", "Стеклянные исходящие сообщения", False), ("chat_show_avatars", "Показывать аватары", True), ("chat_show_timestamps", "Показывать время сообщений", True), ("chat_compact_mode", "Компактный режим", False), ("chat_media_autoplay", "Автовоспроизведение медиа", False)):
            check = QCheckBox(label)
            check.setChecked(owner.ui_settings.value(key, fallback, type=bool))
            checks.append((key, check))
            layout.addWidget(check)
        save = QPushButton("СОХРАНИТЬ НАСТРОЙКИ ЧАТА")
        save.setObjectName("settingsTileButton")
        save.clicked.connect(lambda: ([(owner.ui_settings.setValue(key, check.isChecked())) for key, check in checks], owner.ui_settings.sync(), owner.assistant_label.setText("Настройки чата сохранены")))
        actions.addWidget(save)
    section_page("ЧАТ", "История, вложения, реакции, закрепления и медиаплееры.", extra_builder=chat_inline)
