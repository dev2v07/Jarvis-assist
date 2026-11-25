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

    # Voice Mode 2.0: how Jarvis can be interrupted and how answers are
    # voiced.  Stored by the backend in the runtime config; the combos only
    # show the backend's confirmed value.
    owner.voice_barge_in_combo = QComboBox()
    owner.voice_barge_in_combo.addItem("Любая речь", "any")
    owner.voice_barge_in_combo.addItem("Только стоп-слова", "stopwords")
    owner.voice_barge_in_combo.setToolTip(
        "Как перебить Jarvis, пока он говорит. С колонками и громким звуком "
        "надёжнее «Только стоп-слова»; с наушниками работает любая речь."
    )
    voice_form.addRow(QLabel("Перебивание"), owner.voice_barge_in_combo)
    owner.voice_tts_streaming_combo = QComboBox()
    owner.voice_tts_streaming_combo.addItem("По предложениям (быстрее начинает)", "sentences")
    owner.voice_tts_streaming_combo.addItem("Одним запросом (как раньше)", "off")
    voice_form.addRow(QLabel("Озвучивание ответа"), owner.voice_tts_streaming_combo)
    owner.voice_fish_stream_combo = QComboBox()
    owner.voice_fish_stream_combo.addItem("Потоком: говорит сразу (быстрее)", "on")
    owner.voice_fish_stream_combo.addItem("Целым файлом", "off")
    voice_form.addRow(QLabel("Голос Fish"), owner.voice_fish_stream_combo)
    owner.voice_stt_final_combo = QComboBox()
    owner.voice_stt_final_combo.addItem("Vosk (как сейчас)", "off")
    owner.voice_stt_final_combo.addItem("GigaAM v3 (точнее, нужен onnx-asr)", "gigaam")
    voice_form.addRow(QLabel("Распознавание"), owner.voice_stt_final_combo)

    # Voice 2.0: one Jarvis, many models.  Auto picks a free fast cloud model
    # when the network works and the local model otherwise.
    owner.intelligence_mode_combo = QComboBox()
    owner.intelligence_mode_combo.addItem("Авто (рекомендуется)", "auto")
    owner.intelligence_mode_combo.addItem("Только онлайн-модели", "online")
    owner.intelligence_mode_combo.addItem("Только локальная модель", "local")
    owner.intelligence_mode_combo.setToolTip(
        "Авто: свободная быстрая облачная модель, а без сети или при сбое локальная. "
        "История разговора общая, переключение незаметно."
    )
    voice_form.addRow(QLabel("Интеллект"), owner.intelligence_mode_combo)
    owner.nvidia_key_edit = QLineEdit()
    owner.nvidia_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
    owner.nvidia_key_edit.setPlaceholderText("Свой ключ NVIDIA API (необязательно)")
    owner.nvidia_key_save = QPushButton("Сохранить ключ")
    key_row = QHBoxLayout()
    key_row.addWidget(owner.nvidia_key_edit, 1)
    key_row.addWidget(owner.nvidia_key_save)
    voice_form.addRow(QLabel("Ключ NVIDIA"), key_row)
    owner.intelligence_status_label = QLabel("")
    owner.intelligence_status_label.setObjectName("settingsHint")
    owner.intelligence_status_label.setWordWrap(True)
    voice_form.addRow(QLabel("Сейчас отвечает"), owner.intelligence_status_label)
    # Visible confirmation: every switch is saved at once by the backend.
    owner.voice_saved_label = QLabel("")
    owner.voice_saved_label.setObjectName("settingsHint")
    voice_form.addRow(QLabel(""), owner.voice_saved_label)

    def show_saved(ok: bool, text: str = "") -> None:
        owner.voice_saved_label.setText(text or ("✓ Сохранено" if ok else "Не удалось сохранить, проверьте, запущен ли Jarvis"))
        owner.voice_saved_label.setStyleSheet("color: #3fd07a;" if ok else "color: #ff6b6b;")
        QTimer.singleShot(4000, lambda: owner.voice_saved_label.setText(""))

    def apply_voice_behaviour(data):
        data = data or {}
        for combo, key in (
            (owner.voice_barge_in_combo, "barge_in"),
            (owner.voice_tts_streaming_combo, "tts_streaming"),
            (owner.voice_fish_stream_combo, "fish_stream"),
            (owner.voice_stt_final_combo, "stt_final"),
            (owner.intelligence_mode_combo, "intelligence_mode"),
        ):
            index = combo.findData(str(data.get(key) or ""))
            if index >= 0:
                combo.blockSignals(True)
                combo.setCurrentIndex(index)
                combo.blockSignals(False)
        intelligence = data.get("intelligence") or {}
        parts = []
        if intelligence.get("last_provider"):
            parts.append(f"{intelligence.get('last_provider')} · {intelligence.get('last_model') or ''}".strip(" ·"))
        else:
            parts.append("модель ещё не отвечала в этом запуске")
        parts.append("ключ NVIDIA сохранён" if data.get("nvidia_key_set") else "ключ NVIDIA не задан")
        if data.get("vram_warning"):
            parts.append("⚠ " + str(data["vram_warning"]))
        owner.intelligence_status_label.setText("\n".join(parts))

    def save_voice_behaviour(*_args, extra=None):
        payload = {
            "barge_in": owner.voice_barge_in_combo.currentData(),
            "tts_streaming": owner.voice_tts_streaming_combo.currentData(),
            "fish_stream": owner.voice_fish_stream_combo.currentData(),
            "stt_final": owner.voice_stt_final_combo.currentData(),
            "intelligence_mode": owner.intelligence_mode_combo.currentData(),
        }
        payload.update(extra or {})
        saved_text = "✓ Ключ сохранён" if "nvidia_api_key" in (extra or {}) else ""

        def saved(data):
            apply_voice_behaviour(data)
            show_saved(True, saved_text)

        owner._run_network_operation(
            "voice-settings-save",
            saved,
            lambda _error: show_saved(False),
            payload=payload,
        )

    def save_nvidia_key():
        key = owner.nvidia_key_edit.text().strip()
        owner.nvidia_key_edit.clear()
        save_voice_behaviour(extra={"nvidia_api_key": key})

    owner.voice_barge_in_combo.currentIndexChanged.connect(save_voice_behaviour)
    owner.voice_tts_streaming_combo.currentIndexChanged.connect(save_voice_behaviour)
    owner.voice_fish_stream_combo.currentIndexChanged.connect(save_voice_behaviour)
    owner.voice_stt_final_combo.currentIndexChanged.connect(save_voice_behaviour)
    owner.intelligence_mode_combo.currentIndexChanged.connect(save_voice_behaviour)
    owner.nvidia_key_save.clicked.connect(save_nvidia_key)
    if hasattr(owner, "_run_network_operation"):
        QTimer.singleShot(
            0,
            lambda: owner._run_network_operation(
                "voice-settings-load", apply_voice_behaviour, lambda _error: None
            ),
        )
    # Long combo items and status texts used to set the card's minimum width
    # beyond the visible panel, so fields and text were cut on the right.
    voice_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
    voice_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    for widget in (owner.audio_source_combo, owner.voice_model_combo, owner.voice_barge_in_combo,
                   owner.voice_tts_streaming_combo, owner.voice_fish_stream_combo, owner.voice_stt_final_combo,
                   owner.intelligence_mode_combo):
        widget.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        widget.setMinimumContentsLength(12)
        widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    for widget in (owner.voice_model_status_label, owner.intelligence_status_label):
        widget.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        widget.setMinimumWidth(0)
    voice_page.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    voice_page.setMinimumWidth(0)
    voice_layout.addLayout(voice_form)
    voice_layout.addStretch(1)
    voice_actions = QHBoxLayout()
    voice_actions.addWidget(save_voice_model_button)
    voice_actions.addStretch(1)
    voice_layout.addLayout(voice_actions)
    QTimer.singleShot(0, owner.apply_hardware_settings)
    return voice_page
