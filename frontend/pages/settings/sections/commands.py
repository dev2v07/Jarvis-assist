"""Settings section."""
from __future__ import annotations

import json
import os
from pathlib import Path

from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *


def build_commands_section(owner, section_page, resolve_commands_path):
    def commands_inline(layout, edits, actions):
        command_path = resolve_commands_path()
        search = QLineEdit()
        search.setPlaceholderText("Поиск команды или голосовой фразы")
        layout.addWidget(search)
        command_view = QListWidget()
        command_view.setObjectName("commandsPreview")
        command_view.setMinimumSize(560, 300)
        command_view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        command_view.setSpacing(5)
        layout.addWidget(command_view, 1)
        count_label = QLabel()
        count_label.setObjectName("settingsHint")
        layout.addWidget(count_label)
        try:
            import yaml
            if not command_path.is_file():
                raise FileNotFoundError(str(command_path))
            command_data = yaml.safe_load(command_path.read_text(encoding="utf-8")) or {}
            command_rows = []
            for intent, phrases in command_data.items():
                values = [str(item) for item in (phrases or [])]
                command_rows.append((str(intent), values))
                item = QListWidgetItem(f"{str(intent).upper()}\n" + "  • " + "\n  • ".join(values))
                item.setData(Qt.UserRole, " ".join([str(intent), *values]).lower())
                command_view.addItem(item)
            count_label.setText(f"Команд: {len(command_rows)}. Выберите фразу — обработка идёт через существующий router.")

            def filter_commands(value):
                needle = value.lower().strip()
                visible = 0
                for index in range(command_view.count()):
                    item = command_view.item(index)
                    show = not needle or needle in str(item.data(Qt.UserRole))
                    item.setHidden(not show)
                    visible += int(show)
                count_label.setText(f"Показано: {visible} из {len(command_rows)} команд")

            search.textChanged.connect(filter_commands)
        except Exception as error:
            command_view.addItem(f"Не удалось прочитать commands.yaml: {error}")
        edit_button = QPushButton("ОТКРЫТЬ ФАЙЛ КОМАНД")
        edit_button.clicked.connect(lambda: os.startfile(str(command_path)))
        actions.addWidget(edit_button)
        add_button = QPushButton("ДОБАВИТЬ СВОЮ КОМАНДУ")
        add_button.clicked.connect(lambda: owner.open_preference_dialog("КОМАНДЫ JARVIS", fields=(("custom_commands", "Дополнительные команды", ""),)))
        actions.addWidget(add_button)
    section_page("КОМАНДЫ JARVIS", "Системные команды загружаются из backend/voice_engine/commands.yaml.", extra_builder=commands_inline)
