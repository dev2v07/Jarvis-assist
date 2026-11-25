"""Chat dialogs: native video, preferences and profile."""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)


class NativeVideoDialog(QDialog):
    """Crazy Tad-compatible native fallback when WebEngine has no codec."""

    def __init__(self, source: QUrl, parent=None):
        super().__init__(parent)
        self.setWindowTitle("ВИДЕО")
        self.resize(820, 520)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        layout = QVBoxLayout(self)
        self.video = QVideoWidget(self)
        layout.addWidget(self.video)
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video)
        self.player.setSource(source)
        self.audio.setVolume(0.85)
        self.player.play()

    def closeEvent(self, event):
        self.player.stop()
        super().closeEvent(event)


class JarvisChatSettingsDialog(QDialog):
    """Firm-style chat preferences backed by the native settings store."""
    def __init__(self, parent):
        super().__init__(parent)
        self.owner = parent
        self.setWindowTitle("НАСТРОЙКИ ЧАТА")
        self.resize(520, 500)
        root = QVBoxLayout(self)
        title = QLabel("НАСТРОЙКИ ЧАТА")
        title.setObjectName("settingsTitle")
        root.addWidget(title)
        box = QGroupBox("ВНЕШНИЙ ВИД И ПОВЕДЕНИЕ")
        box.setObjectName("settingsTile")
        form = QFormLayout(box)
        self.incoming_glass = QCheckBox("Стеклянные входящие сообщения")
        self.outgoing_glass = QCheckBox("Стеклянные исходящие сообщения")
        self.avatars = QCheckBox("Показывать аватары")
        self.timestamps = QCheckBox("Показывать время сообщений")
        self.compact = QCheckBox("Компактный режим")
        self.autoplay = QCheckBox("Автовоспроизведение видео")
        defaults = {
            "incoming_glass": (self.incoming_glass, "chat_incoming_acrylic", False),
            "outgoing_glass": (self.outgoing_glass, "chat_outgoing_acrylic", False),
            "avatars": (self.avatars, "chat_show_avatars", True),
            "timestamps": (self.timestamps, "chat_show_timestamps", True),
            "compact": (self.compact, "chat_compact_mode", False),
            "autoplay": (self.autoplay, "chat_media_autoplay", False),
        }
        for check, key, fallback in defaults.values():
            check.setChecked(parent.ui_settings.value(key, fallback, type=bool))
            form.addRow(check)
        self.page_size = QSpinBox()
        self.page_size.setRange(10, 100)
        self.page_size.setValue(int(parent.ui_settings.value("chat_history_page_size", 25)))
        form.addRow("Сообщений за страницу", self.page_size)
        root.addWidget(box)
        root.addStretch()
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("СОХРАНИТЬ")
        buttons.button(QDialogButtonBox.Cancel).setText("ОТМЕНА")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def values(self):
        return {
            "incoming_bubble_acrylic": self.incoming_glass.isChecked(),
            "outgoing_bubble_acrylic": self.outgoing_glass.isChecked(),
            "show_avatars": self.avatars.isChecked(),
            "show_timestamps": self.timestamps.isChecked(),
            "compact_mode": self.compact.isChecked(),
            "media_autoplay": self.autoplay.isChecked(),
            "chat_history_page_size": self.page_size.value(),
        }


class JarvisChatProfileDialog(QDialog):
    """Profile card opened from the Jarvis Chat header/avatar."""
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("ПРОФИЛЬ JARVIS CHAT")
        self.resize(420, 360)
        root = QVBoxLayout(self)
        avatar = QLabel("J")
        avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        avatar.setFixedSize(82, 82)
        avatar.setStyleSheet(f"background:{parent.accent_hex}; color:#071116; border-radius:41px; font-size:34px; font-weight:700;")
        root.addWidget(avatar, 0, Qt.AlignmentFlag.AlignHCenter)
        name = QLabel("JARVIS CHAT")
        name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name.setStyleSheet("font-size:20px; font-weight:700;")
        root.addWidget(name)
        info = QLabel("Локальный AI-ассистент\nПровайдер и модель выбираются в шапке чата")
        info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(info)
        prompt = QLineEdit(parent.ui_settings.value("chat_system_prompt", "") or "")
        prompt.setPlaceholderText("Системная инструкция для Jarvis (необязательно)")
        root.addWidget(prompt)
        save = QPushButton("СОХРАНИТЬ ПРОФИЛЬ")
        save.clicked.connect(lambda: (parent.ui_settings.setValue("chat_system_prompt", prompt.text().strip()), self.accept()))
        root.addWidget(save)
