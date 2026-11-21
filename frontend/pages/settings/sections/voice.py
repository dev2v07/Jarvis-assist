"""Settings section."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *




def build_voice_section(owner):
    voice_page = QFrame()
    voice_page.setObjectName("settingsCard")
    voice_page.setMaximumWidth(960)
    voice_layout = QVBoxLayout(voice_page)
    voice_layout.setContentsMargins(20, 20, 20, 20)
    voice_layout.setSpacing(14)
    voice_form = QFormLayout()
    voice_form.setSpacing(14)
    voice_title = QLabel("ГОЛОС AI")
    voice_title.setObjectName("settingsCardTitle")
    voice_layout.addWidget(voice_title)
    voice_hint = QLabel(
        "Микрофон, голосовая модель и фраза диагностики. Состояние модели "
        "проверяется фактическим backend-инференсом."
    )
    voice_hint.setObjectName("settingsHint")
    voice_hint.setWordWrap(True)
    voice_layout.addWidget(voice_hint)

    owner.startup_diagnostic_check = QCheckBox("Говорить диагностику при запуске")
    owner.startup_diagnostic_check.setChecked(
        owner.ui_settings.value("startup_diagnostic_enabled", True, type=bool)
    )
    owner.startup_diagnostic_check.toggled.connect(owner.set_startup_diagnostic_enabled)
    voice_form.addRow(owner.startup_diagnostic_check)

    owner.audio_source_combo = QComboBox()
    for label, device_id in owner.enumerate_audio_sources():
        owner.audio_source_combo.addItem(label, device_id)
    audio_index = owner.audio_source_combo.findData(owner.hardware_settings["audio_input_device"])
    owner.audio_source_combo.setCurrentIndex(max(0, audio_index))
    owner.audio_source_combo.currentIndexChanged.connect(owner.apply_hardware_settings)
    voice_form.addRow(QLabel("Микрофон"), owner.audio_source_combo)

    owner.voice_model_combo = QComboBox()
    owner.voice_model_combo.addItem(
        "Fish Audio — Джарвис (облачный профиль)", "fish_jarvis"
    )
    owner.voice_model_combo.addItem(
        "Fish Audio — Дин Винчестер (отдельный ключ)", "fish_dean"
    )
    stored_voice_model = str(
        owner.ui_settings.value("voice_model_id", "fish_jarvis") or "fish_jarvis"
    ).strip().lower()
    if stored_voice_model not in {"fish_jarvis", "fish_dean"}:
        stored_voice_model = "fish_jarvis"
        owner.ui_settings.setValue("voice_model_id", stored_voice_model)
        owner.ui_settings.sync()
    voice_model_index = owner.voice_model_combo.findData(stored_voice_model)
    owner.voice_model_combo.setCurrentIndex(max(0, voice_model_index))
    voice_form.addRow(QLabel("Голосовая модель"), owner.voice_model_combo)
    save_voice_model_button = QPushButton("СОХРАНИТЬ ГОЛОСОВУЮ МОДЕЛЬ")
    save_voice_model_button.setObjectName("settingsTileButton")
    save_voice_model_button.clicked.connect(owner.apply_voice_model_setting)
    owner.voice_model_status_label = QLabel("Проверка доступности…")
    owner.voice_model_status_label.setObjectName("settingsHint")
    owner.voice_model_status_label.setWordWrap(True)
    voice_form.addRow(QLabel("Статус голоса"), owner.voice_model_status_label)
    voice_form.addRow(QLabel("Фактический движок"), QLabel(
        "Fish Audio: S2.1 Pro Free"
    ))
    voice_layout.addLayout(voice_form)
    voice_layout.addStretch(1)
    voice_actions = QHBoxLayout()
    voice_actions.addWidget(save_voice_model_button)
    voice_actions.addStretch(1)
    voice_layout.addLayout(voice_actions)
    QTimer.singleShot(0, owner.apply_hardware_settings)
    return voice_page
