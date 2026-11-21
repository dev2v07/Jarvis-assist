"""IRON/HUD settings dialog (layers, metrics, motion, calibration, CPU dots)."""

from __future__ import annotations

import json

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from features.hud.panels import (
    DATE_FORMAT_OPTIONS,
    PANEL_ASSIGNMENT_KEYS,
    PANEL_ASSIGNMENT_OPTIONS,
    TIME_FORMAT_OPTIONS,
)
from features.weather.dialogs import WeatherLayoutEditorDialog
from jarvis_hud import JarvisHUD


class WidgetSettingsDialog(QDialog):
    """Standalone HUD settings: layers, metrics and panel assignments."""

    def __init__(self, parent, settings):
        super().__init__(parent)
        self.setWindowTitle("НАСТРОЙКИ IRON")
        self.setModal(False)
        self.resize(820, 760)
        self.settings = settings
        self.layer_checks = {}
        self.metric_checks = {}
        self.action_combos = {}
        self.target_edits = {}
        self.motion_spins = {}
        self.weather_settings = json.loads(json.dumps(settings.get("weather", {})))

        outer = QVBoxLayout(self)
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self.setAutoFillBackground(True)
        self.setStyleSheet("QDialog { background: #151a21; color: #ffffff; }")
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("QScrollArea { background: #151a21; border: none; }")
        content_widget = QWidget()
        content_widget.setAutoFillBackground(True)
        content_widget.setStyleSheet("QWidget { background: #151a21; color: #ffffff; }")
        root = QVBoxLayout(content_widget)
        root.setContentsMargins(12, 12, 12, 12)
        scroll.setWidget(content_widget)
        outer.addWidget(scroll)
        title = QLabel("НАСТРОЙКИ ВИДЖЕТА IRON")
        title.setObjectName("settingsTitle")
        root.addWidget(title)
        hint = QLabel("Слои, метрики и назначения кнопок сохраняются отдельно от общих настроек приложения.")
        hint.setObjectName("settingsHint")
        root.addWidget(hint)

        self.status_widget_enabled = QCheckBox("Плавающее окно состояния Jarvis")
        self.status_widget_enabled.setChecked(settings.get("status_widget_enabled", True))
        root.addWidget(self.status_widget_enabled)

        content = QHBoxLayout()
        layers_box = QGroupBox("СЛОИ")
        layers_box.setObjectName("settingsTile")
        layers_layout = QVBoxLayout(layers_box)
        layer_values = settings.get("layers", {})
        for name in ("BG1", "BG2/BG000", "BG3", "BG4", "BG5", "BG6", "ROTATOR 1", "ROTATOR 2"):
            check = QCheckBox(name)
            check.setChecked(layer_values.get(name, True))
            self.layer_checks[name] = check
            layers_layout.addWidget(check)
        content.addWidget(layers_box)

        metrics_box = QGroupBox("МЕТРИКИ")
        metrics_box.setObjectName("settingsTile")
        metrics_layout = QVBoxLayout(metrics_box)
        metric_values = settings.get("metrics", {})
        for name in ("CPU", "RAM", "GPU", "DISK"):
            check = QCheckBox(name)
            check.setChecked(metric_values.get(name, True))
            self.metric_checks[name] = check
            metrics_layout.addWidget(check)
        metrics_layout.addStretch()
        content.addWidget(metrics_box)
        root.addLayout(content)

        motion_box = QGroupBox("АНИМАЦИЯ И РАЗМЕРЫ")
        motion_box.setObjectName("settingsTile")
        motion_layout = QFormLayout(motion_box)
        motion_values = settings.get("motion", {})
        motion_fields = (
            ("ROTATOR 1 — размер (%)", "rotator_1_size", 100, 25, 200),
            ("ROTATOR 1 — оборот (сек.)", "rotator_1_seconds", 75, 1, 600),
            ("ROTATOR 2 — размер (%)", "rotator_2_size", 100, 25, 200),
            ("ROTATOR 2 — оборот (сек.)", "rotator_2_seconds", 125, 1, 600),
            ("BG000 — размер (%)", "bg000_size", 100, 25, 200),
            ("BG000 — оборот (сек.)", "bg000_seconds", 40, 1, 600),
        )
        for label, key, fallback, minimum, maximum in motion_fields:
            spin = QSpinBox()
            spin.setRange(minimum, maximum)
            spin.setValue(int(motion_values.get(key, fallback)))
            spin.setSuffix(" %" if "size" in key else " сек")
            self.motion_spins[key] = spin
            motion_layout.addRow(QLabel(label), spin)
        root.addWidget(motion_box)

        datetime_box = QGroupBox("ВРЕМЯ И ДАТА HUD")
        datetime_box.setObjectName("settingsTile")
        datetime_layout = QFormLayout(datetime_box)
        datetime_values = settings.get("datetime", {})
        self.time_format_combo = QComboBox()
        for label, value in TIME_FORMAT_OPTIONS:
            self.time_format_combo.addItem(label, value)
        self.time_format_combo.setCurrentIndex(max(
            0, self.time_format_combo.findData(datetime_values.get("time_format", "%H:%M"))
        ))
        datetime_layout.addRow(QLabel("Формат времени"), self.time_format_combo)
        self.time_size_spin = QSpinBox()
        self.time_size_spin.setRange(6, 48)
        self.time_size_spin.setSuffix(" px")
        self.time_size_spin.setValue(int(datetime_values.get("time_size", 14)))
        datetime_layout.addRow(QLabel("Размер времени"), self.time_size_spin)
        self.date_format_combo = QComboBox()
        for label, value in DATE_FORMAT_OPTIONS:
            self.date_format_combo.addItem(label, value)
        self.date_format_combo.setCurrentIndex(max(
            0, self.date_format_combo.findData(datetime_values.get("date_format", "ORDINAL"))
        ))
        datetime_layout.addRow(QLabel("Формат даты"), self.date_format_combo)
        self.date_size_spin = QSpinBox()
        self.date_size_spin.setRange(6, 36)
        self.date_size_spin.setSuffix(" px")
        self.date_size_spin.setValue(int(datetime_values.get("date_size", 8)))
        datetime_layout.addRow(QLabel("Размер даты"), self.date_size_spin)
        root.addWidget(datetime_box)

        labels_box = QGroupBox("КАЛИБРОВКА МЕТОК 0 / 50 / 100")
        labels_box.setObjectName("settingsTile")
        labels_layout = QVBoxLayout(labels_box)
        labels_hint = QLabel(
            "Выберите метку, перетащите её прямо по HUD или задайте координаты вручную. "
            "Координаты хранятся в системе HUD 710×710, а не в координатах окна Windows."
        )
        labels_hint.setWordWrap(True)
        labels_hint.setObjectName("settingsHint")
        labels_layout.addWidget(labels_hint)
        self.owner = parent
        self._original_scale_labels = json.loads(json.dumps(
            settings.get("scale_labels") or JarvisHUD.SCALE_LABEL_DEFAULTS
        ))
        self.scale_labels = json.loads(json.dumps(self._original_scale_labels))
        self._scale_label_drag_active = False
        label_row = QHBoxLayout()
        label_row.addWidget(QLabel("Метка"))
        self.scale_label_combo = QComboBox()
        self.scale_label_combo.addItems(["0", "50", "100"])
        label_row.addWidget(self.scale_label_combo)
        label_row.addSpacing(12)
        self.scale_label_drag = QCheckBox("Перетаскивать метку мышью")
        label_row.addWidget(self.scale_label_drag)
        label_row.addStretch(1)
        labels_layout.addLayout(label_row)

        self.scale_label_spins = {}
        fields = (
            ("x", "X", 0, 710, " px"),
            ("y", "Y", 0, 710, " px"),
            ("size", "Размер шрифта", 4, 96, " px"),
            ("scale", "Масштаб", 10, 400, " %"),
        )
        fields_layout = QGridLayout()
        for index, (key, text, minimum, maximum, suffix) in enumerate(fields):
            spin = QSpinBox()
            spin.setRange(minimum, maximum)
            spin.setSuffix(suffix)
            spin.setValue(int(float(self.scale_labels["0"].get(key, 0))))
            self.scale_label_spins[key] = spin
            fields_layout.addWidget(QLabel(text), 0, index)
            fields_layout.addWidget(spin, 1, index)
            spin.valueChanged.connect(self._write_scale_label_fields)
        labels_layout.addLayout(fields_layout)
        reset_row = QHBoxLayout()
        reset_selected = QPushButton("СБРОСИТЬ ВЫБРАННУЮ")
        reset_all = QPushButton("СБРОСИТЬ ВСЕ")
        reset_selected.clicked.connect(self._reset_selected_scale_label)
        reset_all.clicked.connect(self._reset_all_scale_labels)
        reset_row.addWidget(reset_selected)
        reset_row.addWidget(reset_all)
        reset_row.addStretch(1)
        labels_layout.addLayout(reset_row)
        self.scale_label_combo.currentTextChanged.connect(self._load_scale_label_fields)
        self.scale_label_drag.toggled.connect(self._toggle_scale_label_drag)
        root.addWidget(labels_box)
        self._load_scale_label_fields(self.scale_label_combo.currentText())

        dots_box = QGroupBox("ТОЧКИ ЗАГРУЗКИ CPU")
        dots_box.setObjectName("settingsTile")
        dots_layout = QVBoxLayout(dots_box)
        dots_hint = QLabel(
            "Настройка синих точек загрузки: положение, размер, масштаб и прозрачность. "
            "Включите перетаскивание и двигайте точки прямо по HUD."
        )
        dots_hint.setWordWrap(True)
        dots_hint.setObjectName("settingsHint")
        dots_layout.addWidget(dots_hint)
        self._original_cpu_dots = json.loads(json.dumps(
            settings.get("cpu_dots") or {
                "x": 362.6, "y": 356.6, "size": 150, "scale": 100, "opacity": 100,
                "brightness": 100, "glow": 20,
            }
        ))
        self.cpu_dots = json.loads(json.dumps(self._original_cpu_dots))
        self._cpu_dots_drag_active = False
        self.cpu_dots_drag = QCheckBox("Перетаскивать точки мышью")
        dots_layout.addWidget(self.cpu_dots_drag)
        self.cpu_dots_spins = {}
        dots_fields = (
            ("x", "X", 0, 710, " px"),
            ("y", "Y", 0, 710, " px"),
            ("size", "Радиус", 50, 220, " px"),
            ("scale", "Масштаб", 50, 200, " %"),
            ("opacity", "Прозрачность", 10, 100, " %"),
            ("brightness", "Яркость", 10, 200, " %"),
            ("glow", "Свечение", 0, 100, " %"),
        )
        dots_grid = QGridLayout()
        for index, (key, text, minimum, maximum, suffix) in enumerate(dots_fields):
            spin = QSpinBox()
            spin.setRange(minimum, maximum)
            spin.setSuffix(suffix)
            spin.setValue(int(float(self.cpu_dots.get(key, 0))))
            self.cpu_dots_spins[key] = spin
            row = 0 if index < 4 else 2
            column = index if index < 4 else index - 4
            dots_grid.addWidget(QLabel(text), row, column)
            dots_grid.addWidget(spin, row + 1, column)
            spin.valueChanged.connect(self._write_cpu_dots_fields)
        dots_layout.addLayout(dots_grid)
        dots_reset = QPushButton("СБРОСИТЬ ТОЧКИ")
        dots_reset.clicked.connect(self._reset_cpu_dots)
        dots_layout.addWidget(dots_reset)
        self.cpu_dots_drag.toggled.connect(self._toggle_cpu_dots_drag)
        root.addWidget(dots_box)

        weather_box = QGroupBox("ВИЗУАЛЬНАЯ НАСТРОЙКА ПОГОДЫ")
        weather_box.setObjectName("settingsTile")
        weather_layout = QVBoxLayout(weather_box)
        weather_layout.addWidget(QLabel("Отдельно настрой город, температуру, описание и размер картинки."))
        weather_editor_button = QPushButton("ОТКРЫТЬ ВИЗУАЛЬНЫЙ РЕДАКТОР")
        weather_editor_button.clicked.connect(self.open_weather_editor)
        weather_layout.addWidget(weather_editor_button)
        root.addWidget(weather_box)

        assignments = QGroupBox("НАЗНАЧЕНИЕ ПАНЕЛЕЙ")
        assignments.setObjectName("settingsTile")
        assignments_layout = QFormLayout(assignments)
        action_values = settings.get("actions", {})
        target_values = settings.get("targets", {})
        for key in PANEL_ASSIGNMENT_KEYS:
            combo = QComboBox()
            combo.addItems(PANEL_ASSIGNMENT_OPTIONS)
            combo.setCurrentText(action_values.get(key, key))
            self.action_combos[key] = combo
            target = QLineEdit(target_values.get(key, ""))
            target.setPlaceholderText("EXE, папка или URL — для CUSTOM")
            self.target_edits[key] = target
            row = QHBoxLayout()
            row.addWidget(combo, 1)
            row.addWidget(target, 2)
            assignments_layout.addRow(QLabel(key), row)
        assignment_scroll = QScrollArea()
        assignment_scroll.setWidgetResizable(True)
        assignment_scroll.setFrameShape(QFrame.NoFrame)
        assignment_scroll.setWidget(assignments)
        root.addWidget(assignment_scroll, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("СОХРАНИТЬ")
        buttons.button(QDialogButtonBox.Cancel).setText("ОТМЕНА")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _apply_cpu_dots(self):
        hud = getattr(self.owner, "hud", None)
        if hud is not None:
            hud.set_cpu_dots_settings(self.cpu_dots)

    def _write_cpu_dots_fields(self, *_args):
        for key, spin in self.cpu_dots_spins.items():
            self.cpu_dots[key] = spin.value()
        self._apply_cpu_dots()
        if self._cpu_dots_drag_active:
            hud = getattr(self.owner, "hud", None)
            if hud is not None:
                hud.begin_cpu_dots_calibration(self._on_cpu_dots_dragged)

    def _on_cpu_dots_dragged(self, x, y):
        self.cpu_dots["x"] = round(float(x))
        self.cpu_dots["y"] = round(float(y))
        for key in ("x", "y"):
            spin = self.cpu_dots_spins[key]
            spin.blockSignals(True)
            spin.setValue(int(self.cpu_dots[key]))
            spin.blockSignals(False)
        self._apply_cpu_dots()

    def _toggle_cpu_dots_drag(self, enabled):
        self._cpu_dots_drag_active = bool(enabled)
        hud = getattr(self.owner, "hud", None)
        if hud is None:
            return
        if enabled:
            self._write_cpu_dots_fields()
            hud.begin_cpu_dots_calibration(self._on_cpu_dots_dragged)
            hud.raise_()
        else:
            hud.end_cpu_dots_calibration()
            owner = getattr(self, "owner", None)
            if owner is not None and hasattr(owner, "raise_hud_controls"):
                owner.raise_hud_controls()

    def _reset_cpu_dots(self):
        self.cpu_dots = {"x": 362.6, "y": 356.6, "size": 150, "scale": 100, "opacity": 100, "brightness": 100, "glow": 20}
        for key, spin in self.cpu_dots_spins.items():
            spin.blockSignals(True)
            spin.setValue(int(self.cpu_dots[key]))
            spin.blockSignals(False)
        self._apply_cpu_dots()

    def _apply_scale_labels(self):
        hud = getattr(self.owner, "hud", None)
        if hud is not None:
            hud.set_scale_label_settings(self.scale_labels)

    def _load_scale_label_fields(self, label):
        values = self.scale_labels.get(label)
        if not isinstance(values, dict):
            return
        for key, spin in self.scale_label_spins.items():
            spin.blockSignals(True)
            spin.setValue(round(float(values.get(key, 0))))
            spin.blockSignals(False)

    def _write_scale_label_fields(self, *_args):
        label = self.scale_label_combo.currentText()
        values = self.scale_labels.setdefault(label, {})
        for key, spin in self.scale_label_spins.items():
            values[key] = spin.value()
        self._apply_scale_labels()
        if self._scale_label_drag_active:
            hud = getattr(self.owner, "hud", None)
            if hud is not None:
                hud.begin_scale_label_calibration(label, self._on_scale_label_dragged)

    def _on_scale_label_dragged(self, label, x, y):
        values = self.scale_labels.setdefault(label, {})
        values["x"] = round(float(x))
        values["y"] = round(float(y))
        if label == self.scale_label_combo.currentText():
            for key in ("x", "y"):
                spin = self.scale_label_spins[key]
                spin.blockSignals(True)
                spin.setValue(int(values[key]))
                spin.blockSignals(False)
        self._apply_scale_labels()

    def _toggle_scale_label_drag(self, enabled):
        self._scale_label_drag_active = bool(enabled)
        hud = getattr(self.owner, "hud", None)
        if hud is None:
            return
        if enabled:
            self._write_scale_label_fields()
            hud.begin_scale_label_calibration(
                self.scale_label_combo.currentText(), self._on_scale_label_dragged
            )
            hud.raise_()
        else:
            hud.end_scale_label_calibration()
            owner = getattr(self, "owner", None)
            if owner is not None and hasattr(owner, "raise_hud_controls"):
                owner.raise_hud_controls()

    def _reset_selected_scale_label(self):
        label = self.scale_label_combo.currentText()
        self.scale_labels[label] = json.loads(json.dumps(JarvisHUD.SCALE_LABEL_DEFAULTS[label]))
        self._load_scale_label_fields(label)
        self._apply_scale_labels()

    def _reset_all_scale_labels(self):
        self.scale_labels = json.loads(json.dumps(JarvisHUD.SCALE_LABEL_DEFAULTS))
        self._load_scale_label_fields(self.scale_label_combo.currentText())
        self._apply_scale_labels()

    def _end_scale_calibration(self, restore=False):
        self.scale_label_drag.blockSignals(True)
        self.scale_label_drag.setChecked(False)
        self.scale_label_drag.blockSignals(False)
        self.cpu_dots_drag.blockSignals(True)
        self.cpu_dots_drag.setChecked(False)
        self.cpu_dots_drag.blockSignals(False)
        self._scale_label_drag_active = False
        self._cpu_dots_drag_active = False
        hud = getattr(self.owner, "hud", None)
        if hud is not None:
            hud.end_scale_label_calibration()
            hud.end_cpu_dots_calibration()
            if restore:
                hud.set_scale_label_settings(self._original_scale_labels)
                hud.set_cpu_dots_settings(self._original_cpu_dots)
        owner = getattr(self, "owner", None)
        if owner is not None and hasattr(owner, "raise_hud_controls"):
            owner.raise_hud_controls()

    def accept(self):
        self._end_scale_calibration(restore=False)
        super().accept()

    def reject(self):
        self._end_scale_calibration(restore=True)
        super().reject()

    def closeEvent(self, event):
        self._end_scale_calibration(restore=True)
        super().closeEvent(event)

    def open_weather_editor(self):
        dialog = WeatherLayoutEditorDialog(self, self.weather_settings)
        dialog.setStyleSheet(self.styleSheet())
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.weather_settings = dialog.values()

    def values(self):
        return {
            "status_widget_enabled": self.status_widget_enabled.isChecked(),
            "status_widget_size": self.settings.get("status_widget_size", "medium"),
            "status_widget_position": self.settings.get("status_widget_position", {}),
            "layers": {name: check.isChecked() for name, check in self.layer_checks.items()},
            "metrics": {name: check.isChecked() for name, check in self.metric_checks.items()},
            "actions": {name: combo.currentText() for name, combo in self.action_combos.items()},
            "targets": {name: edit.text().strip() for name, edit in self.target_edits.items()},
            "motion": {name: spin.value() for name, spin in self.motion_spins.items()},
            "datetime": {
                "time_format": self.time_format_combo.currentData(),
                "time_size": self.time_size_spin.value(),
                "date_format": self.date_format_combo.currentData(),
                "date_size": self.date_size_spin.value(),
            },
            "weather": self.weather_settings,
            "scale_labels": json.loads(json.dumps(self.scale_labels)),
            "cpu_dots": json.loads(json.dumps(self.cpu_dots)),
            "panel_positions": self.settings.get("panel_positions", {}),
        }
