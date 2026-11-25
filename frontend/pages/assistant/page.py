"""Assistant/HUD page composition."""

from __future__ import annotations

import sys

from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *

from features.assistant.start_button import StartButton
from jarvis_hud import JarvisHUD


def build_assistant_page(owner):
    assistant_page = QWidget()

    assistant_layout = QVBoxLayout(assistant_page)
    assistant_layout.setContentsMargins(0,0,0,0)
    owner.hud = JarvisHUD(
        owner.accent_color,
        owner.active_font_family,
        owner.text_color,
        calibration_mode="--calibrate-cpu" in sys.argv,
    )
    owner.hud.apply_widget_settings(owner.widget_settings)
    owner.hud.set_datetime_settings(owner.widget_settings.get("datetime", {}))
    owner.hud.setFixedSize(JarvisHUD.HUD_SIZE, JarvisHUD.HUD_SIZE)
    owner.assistant_label = QLabel("Нажмите кнопку чтобы активировать JARVIS")
    owner.assistant_label.setAlignment(Qt.AlignCenter)
    owner.assistant_label.setStyleSheet("color:white; font-size:16px;")
    owner.assistant_label.setFixedSize(JarvisHUD.HUD_SIZE, 42)
    owner.assistant_label.setWordWrap(True)
    owner.assistant_label.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
    # состояние jarvis
    owner.jarvis_state = False

    # кнопка jarvis
    owner.jarvis_button = StartButton("START", owner.text_color, owner.accent_color)
    owner.jarvis_button.setFixedSize(150,150)
    owner.jarvis_button.setObjectName("jarvisStart")
    owner.jarvis_button.setCursor(Qt.PointingHandCursor)

    # эффект свечения вокруг кнопки
    owner.glow = QGraphicsDropShadowEffect()
    owner.glow.setBlurRadius(60)
    owner.glow.setColor(QColor(owner.accent_color))
    owner.glow.setOffset(0)

    # анимация пульса
    owner.pulse_anim = QPropertyAnimation(owner.glow, b"blurRadius")
    owner.pulse_anim.setStartValue(20)
    owner.pulse_anim.setEndValue(200)
    owner.pulse_anim.setDuration(800)
    owner.pulse_anim.setLoopCount(-1)

    # анимация "дыхания" кнопки
    owner.jarvis_button.setGraphicsEffect(owner.glow)

    assistant_layout.addStretch()

    hud_container = QWidget()
    owner.hud_container = hud_container
    hud_container.setFixedSize(JarvisHUD.HUD_SIZE, JarvisHUD.HUD_SIZE)
    hud_container.setMinimumSize(JarvisHUD.HUD_SIZE, JarvisHUD.HUD_SIZE)
    hud_container.setMaximumSize(JarvisHUD.HUD_SIZE, JarvisHUD.HUD_SIZE)
    hud_container.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    stack = QStackedLayout(hud_container)
    stack.setStackingMode(QStackedLayout.StackAll)

    # слой HUD
    stack.addWidget(owner.hud)

    # START is a direct HUD child. A full-size button layer used to sit
    # above the decorative HUD and could swallow clicks from panel buttons.
    owner.jarvis_button.setParent(hud_container)
    owner.jarvis_button.move(
        (JarvisHUD.HUD_SIZE - owner.jarvis_button.width()) // 2,
        (JarvisHUD.HUD_SIZE - owner.jarvis_button.height()) // 2,
    )
    owner.jarvis_button.show()
    owner.jarvis_button.raise_()

    # TECH-A action buttons are direct children of the HUD container so
    # their transparent PNGs stay above the rings without covering START.
    owner.tech_action_buttons = owner.create_tech_action_buttons(hud_container)
    owner.hud_panel_buttons = owner.create_hud_panel_buttons(hud_container)
    # Some transparent decorative layers can receive a near-miss click
    # instead of the child button. Let the HUD itself route that click to
    # the nearest lower panel icon.
    owner.hud.installEventFilter(owner)
    hud_container.installEventFilter(owner)
    QTimer.singleShot(0, owner.raise_hud_controls)

    assistant_layout.addWidget(hud_container, alignment=Qt.AlignCenter)

    assistant_layout.addSpacing(20)

    assistant_layout.addWidget(
    owner.assistant_label,
    alignment=Qt.AlignHCenter
    )
    assistant_layout.addStretch()

    owner.jarvis_button.clicked.connect(owner._toggle_voice_runtime)
    return assistant_page
