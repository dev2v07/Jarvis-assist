"""Small persistent preference editor used by Settings."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
)


class GlassPreferencesDialog(QDialog):
    """Small persistent preference editor used by the unified settings center."""

    def __init__(self, owner, title, fields, checks=()):
        super().__init__(owner)
        self.owner = owner
        self.fields = fields
        self.edits = {}
        self.checks = {}
        self.setWindowTitle(title)
        self.setModal(False)
        self.resize(560, 420)
        self.setAttribute(Qt.WA_TranslucentBackground, owner.visual_settings["transparent_background"])
        self.setWindowOpacity(owner.visual_settings["window_opacity"] / 100.0)
        self.setStyleSheet(owner.dialog_stylesheet())
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 20)
        heading = QLabel(title.upper())
        heading.setObjectName("settingsTitle")
        root.addWidget(heading)
        form = QFormLayout()
        for key, label, default in fields:
            edit = QLineEdit(str(owner.ui_settings.value(key, default)))
            edit.setClearButtonEnabled(True)
            self.edits[key] = edit
            form.addRow(label, edit)
        root.addLayout(form)
        for key, label, default in checks:
            check = QCheckBox(label)
            check.setChecked(owner.ui_settings.value(key, default, type=bool))
            self.checks[key] = check
            root.addWidget(check)
        root.addStretch()
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("СОХРАНИТЬ")
        buttons.button(QDialogButtonBox.Cancel).setText("ОТМЕНА")
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.close)
        root.addWidget(buttons)

    def save(self):
        for key, edit in self.edits.items():
            self.owner.ui_settings.setValue(key, edit.text().strip())
        for key, check in self.checks.items():
            self.owner.ui_settings.setValue(key, check.isChecked())
        self.owner.ui_settings.sync()
        self.accept()
