"""Settings section."""
from __future__ import annotations

import json
import os
from pathlib import Path

from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *

from app.paths import BASE_DIR


def build_data_section(owner, section_page):
    def data_inline(layout, edits, footer):
        layout.addWidget(QLabel("Папка локальных данных"))
        data_path_edit = QLineEdit(str(owner.ui_settings.value("data_path", str(Path(BASE_DIR).parent / "data"))))
        layout.addWidget(data_path_edit)
        backup_status = QLabel("Проверка фоновых резервных копий…")
        backup_status.setObjectName("settingsHint")
        backup_status.setWordWrap(True)
        layout.addWidget(backup_status)

        def refresh_backup_status():
            backup_now.setEnabled(False)
            backup_status.setText("Проверка фоновых резервных копий…")

            def success(data):
                backup_now.setEnabled(True)
                last = data.get('last_backup') or 'ещё не создавалась'
                if data.get("mode") == "manual":
                    backup_status.setText(
                        f"Резервные копии создаются только вручную. Последняя: {last}"
                    )
                else:
                    state = "включены" if data.get("enabled") else "не запущены"
                    backup_status.setText(
                        f"Фоновые резервные копии: {state}; интервал: {data.get('interval_hours', '?')} ч. "
                        f"Последняя: {last}"
                    )

            def failure(_error):
                backup_now.setEnabled(True)
                backup_status.setText("Backend недоступен: статус резервных копий не получен.")

            owner._run_network_operation("backup-status", success, failure)

        def run_backup_now():
            if not backup_now.isEnabled():
                return
            backup_now.setEnabled(False)
            backup_status.setText("Создание резервной копии…")

            def success(data):
                backup_now.setEnabled(True)
                backup_status.setText(f"Резервная копия создана: {data.get('path', '')}")

            def failure(_error):
                backup_now.setEnabled(True)
                backup_status.setText("Backup не выполнен: backend не ответил или вернул ошибку.")

            owner._run_network_operation("backup-run", success, failure)

        save_path = QPushButton("СОХРАНИТЬ ПУТЬ")
        backup_now = QPushButton("СОЗДАТЬ КОПИЮ")
        save_path.setObjectName("settingsTileButton")
        backup_now.setObjectName("settingsTileButton")
        save_path.clicked.connect(lambda: (owner.ui_settings.setValue("data_path", data_path_edit.text().strip()), owner.ui_settings.sync(), backup_status.setText("Путь данных сохранён.")))
        backup_now.clicked.connect(run_backup_now)
        footer.addWidget(save_path)
        footer.addWidget(backup_now)
        QTimer.singleShot(0, refresh_backup_status)

    section_page("ДАННЫЕ", "Папка локальных данных и фоновые резервные копии.", extra_builder=data_inline)
