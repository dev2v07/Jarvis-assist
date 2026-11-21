"""Devices and optional-capability page."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *

from app.paths import BASE_DIR
from features.capabilities.card import CapabilityCard


def build_devices_page(owner):
    devices_page = QFrame()
    devices_page.setObjectName("settingsCard")
    devices_page.setMinimumWidth(0)
    devices_page.setMaximumWidth(960)
    devices_page.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
    devices_layout = QVBoxLayout(devices_page)
    devices_layout.setContentsMargins(20, 12, 20, 20)
    devices_layout.setSpacing(0)
    devices_title = QLabel("УСТРОЙСТВА И ВОЗМОЖНОСТИ")
    devices_title.setObjectName("settingsCardTitle")
    devices_layout.addWidget(devices_title)
    devices_layout.addSpacing(10)
    devices_hint = QLabel(
        "Функции подключаются лениво. Обычные текстовые и голосовые ответы "
        "не запускают камеру, vision, жесты или CAD."
    )
    devices_hint.setObjectName("settingsHint")
    devices_hint.setWordWrap(True)
    devices_layout.addWidget(devices_hint)
    devices_layout.addSpacing(18)
    capability_specs = (
        ("camera", "Камера и видеозахват", "01_camera_video_capture.png"),
        ("vision", "Изображения и распознавание", "02_object_recognition.png"),
        ("gesture", "Жестовое управление", "03_gesture_control.png"),
        ("printer", "Принтер", "04_3d_printer.png"),
        ("cad", "CAD / 3D-генерация", "05_cad_3d_generation.png"),
        ("streaming", "Потоковое аудио / видео", "06_streaming_audio_video.png"),
        ("cuda", "CUDA / GPU", "07_cuda_gpu.png"),
        ("external_devices", "Внешние устройства / LAN", "08_external_devices_lan.png"),
    )
    capability_grid_host = QWidget()
    capability_grid_host.setObjectName("capabilityGrid")
    capability_grid = QGridLayout(capability_grid_host)
    capability_grid.setContentsMargins(0, 8, 0, 8)
    capability_grid.setHorizontalSpacing(14)
    capability_grid.setVerticalSpacing(14)
    capability_grid.setColumnStretch(0, 1)
    capability_grid.setColumnStretch(1, 1)
    capability_cards = {}
    capability_details = {}
    capability_assets_dir = Path(BASE_DIR) / "assets" / "capabilities"
    for index, (capability_id, capability_name, asset_name) in enumerate(capability_specs):
        card = CapabilityCard(capability_name, capability_assets_dir / asset_name)
        capability_grid.addWidget(card, index // 2, index % 2)
        capability_cards[capability_id] = card
    devices_layout.addWidget(capability_grid_host)
    devices_layout.addStretch(1)
    devices_status = QLabel("Проверка возможностей…")
    devices_status.setObjectName("settingsHint")
    devices_status.setWordWrap(True)
    devices_layout.addWidget(devices_status)
    devices_layout.addSpacing(12)

    def refresh_capabilities(deep=False):
        if not refresh_devices.isEnabled():
            return
        refresh_devices.setEnabled(False)
        devices_status.setText("Проверка возможностей…")

        def success(data):
            refresh_devices.setEnabled(True)
            for capability in data.get("capabilities", []):
                capability_id = str(capability.get("id", ""))
                card = capability_cards.get(capability_id)
                if card is None:
                    continue
                available = bool(capability.get("available"))
                capability_details[capability_id] = capability
                card.set_capability_state(
                    str(capability.get("name", capability_id)),
                    available,
                    str(capability.get("status", "нет данных")),
                )
                card.setToolTip(str(capability.get("details") or ""))
            devices_status.setText(
                "Готово. Глубокая проверка необязательных модулей выполняется только по кнопке."
                if not deep else "Глубокая проверка завершена. Тяжёлые адаптеры запускаются только при вызове."
            )

        def failure(_error):
            refresh_devices.setEnabled(True)
            devices_status.setText("Backend недоступен: возможности не получены. Повторите проверку.")

        owner._run_network_operation("capabilities", success, failure, params={"deep": deep})

    def capture_camera():
        if not snapshot_button.isEnabled():
            return
        snapshot_button.setEnabled(False)
        devices_status.setText("Получение кадра…")

        def success(data):
            snapshot_button.setEnabled(True)
            devices_status.setText(f"Кадр сохранён: {data.get('path', 'неизвестный путь')}")

        def failure(_error):
            snapshot_button.setEnabled(True)
            devices_status.setText("Снимок не выполнен: backend не ответил или вернул ошибку.")

        owner._run_network_operation(
            "camera-snapshot", success, failure,
            params={"index": int(owner.hardware_settings.get("video_input_device", 0))},
        )

    def activate_capability(capability_id):
        capability = capability_details.get(capability_id, {})
        details = str(capability.get("details") or "")
        if capability_id == "camera":
            capture_camera()
            return
        if capability_id == "gesture":
            owner._jump_to_settings_section("КОМАНДЫ")
            return
        if capability_id == "streaming":
            owner._jump_to_settings_section("ГОЛОС AI")
            return
        if capability_id == "cuda":
            owner._jump_to_settings_section("AI")
            return
        if capability_id in {"vision", "printer", "cad", "external_devices"}:
            devices_status.setText(
                ((details + " ") if details else "")
                + "Функция вызывается из чата; открыт новый диалог."
            )
            owner.menu.setCurrentRow(1)

    for capability_id, card in capability_cards.items():
        card.clicked.connect(
            lambda _checked=False, selected=capability_id: activate_capability(selected)
        )

    devices_actions = QHBoxLayout()
    devices_actions.setSpacing(12)
    refresh_devices = QPushButton("ОБНОВИТЬ СТАТУСЫ")
    snapshot_button = QPushButton("СДЕЛАТЬ СНИМОК")
    refresh_devices.setObjectName("providerAction")
    snapshot_button.setObjectName("providerAction")
    refresh_devices.setFixedSize(220, 38)
    snapshot_button.setFixedSize(220, 38)
    refresh_devices.clicked.connect(lambda: refresh_capabilities(True))
    snapshot_button.clicked.connect(capture_camera)
    devices_actions.addWidget(refresh_devices)
    devices_actions.addWidget(snapshot_button)
    devices_actions.addStretch(1)
    devices_layout.addLayout(devices_actions)
    QTimer.singleShot(0, refresh_capabilities)
    return devices_page
