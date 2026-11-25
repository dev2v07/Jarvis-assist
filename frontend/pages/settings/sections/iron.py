"""Settings section."""
from __future__ import annotations

import json
import os
from pathlib import Path

from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *


def build_iron_section(owner, section_page):
    def iron_inline(layout, edits, actions):
        layer_box = QGroupBox("СЛОИ")
        layer_layout = QGridLayout(layer_box)
        layer_checks = {}
        for index, name in enumerate(("BG1", "BG2/BG000", "BG3", "BG4", "BG5", "BG6", "ROTATOR 1", "ROTATOR 2")):
            check = QCheckBox(name)
            check.setChecked(owner.widget_settings.get("layers", {}).get(name, True))
            layer_checks[name] = check
            layer_layout.addWidget(check, index // 2, index % 2)
        layout.addWidget(layer_box)
        metric_box = QGroupBox("МЕТРИКИ")
        metric_layout = QHBoxLayout(metric_box)
        metric_checks = {}
        for name in ("CPU", "RAM", "GPU", "DISK"):
            check = QCheckBox(name)
            check.setChecked(owner.widget_settings.get("metrics", {}).get(name, True))
            metric_checks[name] = check
            metric_layout.addWidget(check)
        layout.addWidget(metric_box)
        form = QFormLayout()
        motion_spins = {}
        for key, label, fallback in (("rotator_1_seconds", "ROTATOR 1, сек.", 75), ("rotator_2_seconds", "ROTATOR 2, сек.", 125), ("bg000_seconds", "BG000, сек.", 40)):
            spin = QSpinBox()
            spin.setRange(1, 600)
            spin.setValue(int(owner.widget_settings.get("motion", {}).get(key, fallback)))
            spin.setSuffix(" сек")
            motion_spins[key] = spin
            form.addRow(label, spin)
        layout.addLayout(form)
        save = QPushButton("СОХРАНИТЬ IRON")
        save.setObjectName("settingsTileButton")
        def save_iron():
            owner.widget_settings["layers"] = {key: value.isChecked() for key, value in layer_checks.items()}
            owner.widget_settings["metrics"] = {key: value.isChecked() for key, value in metric_checks.items()}
            owner.widget_settings.setdefault("motion", {}).update({key: value.value() for key, value in motion_spins.items()})
            owner.ui_settings.setValue("widget_settings", json.dumps(owner.widget_settings, ensure_ascii=False))
            owner.hud.apply_widget_settings(owner.widget_settings)
            owner.assistant_label.setText("Настройки IRON сохранены")
        save.clicked.connect(save_iron)
        actions.addWidget(save)
        quick = QPushButton("РАСШИРЕННЫЙ РЕДАКТОР IRON")
        quick.setMinimumWidth(quick.sizeHint().width() + 24)  # never cut the label
        quick.clicked.connect(owner.open_widget_settings)
        actions.addWidget(quick)
    section_page("IRON", "Слои, метрики, панели, размеры и скорость анимаций.", extra_builder=iron_inline)
