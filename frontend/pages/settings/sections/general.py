"""Settings section."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *


from toggle_switch import ToggleSwitch


def build_general_section(owner, windows_autostart_enabled):
    general_page = QFrame()
    owner.general_page = general_page
    general_page.setObjectName("settingsCard")
    general_page.setMinimumSize(0, 0)
    general_page.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    # The settings navigation (240 px) shares the fixed 1280 px shell
    # with the content card.  Keep the card bounded so Qt cannot expand
    # the whole frameless window when the settings page is selected.
    general_page.setMaximumWidth(960)
    # The settings stack must be able to shrink inside the fixed
    # 1280x850 application shell.  A hard 760px minimum here, combined
    # with the header and shell margins, made Qt expand the whole window
    # to 1600x1166 and emit repeated "Unable to set geometry" warnings.
    general_page.setMinimumHeight(0)
    general_layout = QVBoxLayout(general_page)
    general_layout.setContentsMargins(20, 20, 20, 20)
    general_layout.setSpacing(14)

    general_heading = QLabel("ОБЩИЕ")
    general_heading.setObjectName("settingsCardTitle")
    general_layout.addWidget(general_heading)
    general_hint = QLabel("Внешний вид интерфейса и HUD")
    general_hint.setObjectName("settingsHint")
    general_layout.addWidget(general_hint)

    def make_tile():
        tile = QFrame()
        tile.setObjectName("settingsGlassTile")
        tile.setMinimumHeight(62)
        tile_layout = QVBoxLayout(tile)
        tile_layout.setContentsMargins(16, 10, 16, 10)
        tile_layout.setSpacing(3)
        return tile, tile_layout

    font_tile, font_layout = make_tile()
    font_row = QHBoxLayout()
    font_info = QVBoxLayout()
    font_title = QLabel("Шрифт интерфейса")
    font_title.setStyleSheet("font-size:12px; font-weight:700;")
    font_info.addWidget(font_title)
    owner.font_combo = QComboBox(general_page)
    owner.font_combo.addItems(list(owner.tech_font_families.keys()))
    for index in range(owner.font_combo.count()):
        if owner.tech_font_families.get(owner.font_combo.itemText(index)) == owner.active_font_family:
            owner.font_combo.setCurrentIndex(index)
            break
    owner.font_combo.currentTextChanged.connect(owner.apply_font_family)
    owner.font_combo.hide()
    installed_fonts = set(QFontDatabase.families())

    def installed(preferred, fallback="Segoe UI"):
        for family in preferred:
            if family in installed_fonts:
                return family
        return fallback if fallback in installed_fonts else sorted(installed_fonts)[0]

    jarvis_family = owner.tech_font_families.get("Good Times")
    font_choices = (
        (jarvis_family or installed(("Inter", "Segoe UI")), jarvis_family or installed(("Inter", "Segoe UI"))),
        (installed(("Inter", "Segoe UI")), installed(("Inter", "Segoe UI"))),
        (installed(("Arial", "Segoe UI")), installed(("Arial", "Segoe UI"))),
        (owner.tech_font_families.get("Imagine font") or installed(("Times New Roman", "Times", "Segoe UI")),
         owner.tech_font_families.get("Imagine font") or installed(("Times New Roman", "Times", "Segoe UI"))),
    )
    font_choice_row = QHBoxLayout()
    owner._font_choice_buttons = []
    for label, family in font_choices:
        choice = QPushButton(label)
        choice.setFlat(True)
        choice.clicked.connect(lambda checked=False, value=family: owner._set_interface_font_family(value))
        owner._font_choice_buttons.append((choice, family))
        font_choice_row.addWidget(choice, 0, Qt.AlignLeft)
    font_choice_row.addStretch()
    font_info.addLayout(font_choice_row)
    owner._refresh_font_choice_state()
    font_row.addLayout(font_info, 1)
    font_button = QPushButton("Загрузить шрифт")
    font_button.setFixedWidth(126)
    font_button.clicked.connect(owner.load_interface_font)
    font_row.addWidget(font_button, 0, Qt.AlignVCenter)
    font_layout.addLayout(font_row)
    general_layout.addWidget(font_tile)

    accent_tile, accent_layout = make_tile()
    accent_row = QHBoxLayout()
    accent_info = QVBoxLayout()
    accent_title = QLabel("Цвет акцента")
    accent_title.setStyleSheet("font-size:12px; font-weight:700;")
    accent_info.addWidget(accent_title)
    owner.accent_value_label = QLabel(owner.accent_hex.upper())
    owner.accent_value_label.setProperty("role", "hint")
    accent_info.addWidget(owner.accent_value_label)
    accent_row.addLayout(accent_info, 1)
    owner.accent_button = QPushButton("Изменить")
    owner.accent_button.setFixedWidth(126)
    owner.accent_button.clicked.connect(owner.choose_accent_color)
    accent_row.addWidget(owner.accent_button, 0, Qt.AlignVCenter)
    accent_layout.addLayout(accent_row)
    general_layout.addWidget(accent_tile)

    opacity_tile, opacity_layout = make_tile()
    opacity_title_row = QHBoxLayout()
    opacity_title = QLabel("Прозрачность окна")
    opacity_title.setStyleSheet("font-size:12px; font-weight:700;")
    opacity_title_row.addWidget(opacity_title)
    opacity_title_row.addStretch()
    opacity_value_label = QLabel(f"{owner.visual_settings['window_opacity']}%")
    opacity_value_label.setProperty("role", "hint")
    opacity_title_row.addWidget(opacity_value_label)
    opacity_layout.addLayout(opacity_title_row)
    opacity_row = QHBoxLayout()
    owner.window_opacity_spin = QSpinBox(general_page)
    owner.window_opacity_spin.setRange(20, 100)
    owner.window_opacity_spin.setValue(owner.visual_settings["window_opacity"])
    owner.window_opacity_spin.valueChanged.connect(owner.apply_visual_settings)
    owner.window_opacity_spin.valueChanged.connect(lambda value: opacity_value_label.setText(f"{value}%"))
    owner.window_opacity_spin.hide()
    opacity_slider = QSlider(Qt.Orientation.Horizontal)
    owner.opacity_slider = opacity_slider
    opacity_slider.setRange(20, 100)
    opacity_slider.setValue(owner.visual_settings["window_opacity"])
    opacity_slider.valueChanged.connect(owner._set_window_opacity_from_slider)
    opacity_row.addWidget(opacity_slider)
    opacity_layout.addLayout(opacity_row)
    general_layout.addWidget(opacity_tile)

    # Keep the existing runtime hooks available to the rest of the UI;
    # these controls are intentionally not duplicated in this reference
    # frame and remain driven by the redesigned tiles above.
    owner.transparent_background_check = QCheckBox(general_page)
    owner.transparent_background_check.setChecked(owner.visual_settings["transparent_background"])
    owner.transparent_background_check.hide()
    owner.startup_widget_check = QCheckBox(general_page)
    owner.startup_widget_check.setChecked(owner.startup_widget_mode)
    owner.startup_widget_check.toggled.connect(owner.set_startup_widget_mode)
    owner.startup_widget_check.hide()
    owner.windows_autostart_check = QCheckBox(general_page)
    owner.windows_autostart_check.setChecked(windows_autostart_enabled())
    owner.windows_autostart_check.toggled.connect(owner.set_windows_autostart)
    owner.windows_autostart_check.hide()
    owner.video_source_combo = QComboBox(general_page)
    for label, device_id in owner.enumerate_video_sources(
        owner.hardware_settings.get("video_input_device", 0)
    ):
        owner.video_source_combo.addItem(label, device_id)
    video_index = owner.video_source_combo.findData(owner.hardware_settings["video_input_device"])
    owner.video_source_combo.setCurrentIndex(max(0, video_index))
    owner.video_source_combo.currentIndexChanged.connect(owner.apply_hardware_settings)
    owner.video_source_combo.hide()
    owner.acrylic_status = QLabel(general_page)
    owner.acrylic_status.hide()
    owner.font_color_value_label = QLabel(general_page)
    owner.font_color_value_label.hide()
    owner.font_color_button = QPushButton(general_page)
    owner.font_color_button.hide()

    glass_tile, glass_layout = make_tile()
    glass_row = QHBoxLayout()
    glass_info = QVBoxLayout()
    glass_title = QLabel("Стекло / blur")
    glass_title.setStyleSheet("font-size:12px; font-weight:700;")
    glass_info.addWidget(glass_title)
    glass_hint = QLabel("Включено")
    glass_hint.setProperty("role", "hint")
    owner.glass_hint = glass_hint
    glass_info.addWidget(glass_hint)
    glass_row.addLayout(glass_info, 1)
    owner.glass_enabled_check = ToggleSwitch(general_page)
    owner.glass_enabled_check.set_accent_color(owner.accent_hex)
    owner.glass_enabled_check.setChecked(owner.visual_settings["glass_enabled"])
    owner.glass_enabled_check.toggled.connect(owner.apply_visual_settings)
    glass_row.addWidget(owner.glass_enabled_check, 0, Qt.AlignVCenter)
    glass_layout.addLayout(glass_row)
    general_layout.addWidget(glass_tile)

    divider = QFrame()
    divider.setFrameShape(QFrame.Shape.HLine)
    divider.setStyleSheet("color:rgba(255,255,255,24);")
    general_layout.addWidget(divider)
    quick_title = QLabel("Быстрые переходы")
    quick_title.setStyleSheet("font-size:11px; font-weight:600; color:#73909a;")
    general_layout.addWidget(quick_title)
    quick_row = QHBoxLayout()
    for text, section, color in (("AI PROVIDERS", "AI", "#7448e8"), ("IRON / HUD", "IRON", owner.accent_hex), ("CHAT", "ЧАТ", "#5b8995")):
        quick = QPushButton(text)
        quick.setFixedHeight(27)
        quick.setStyleSheet(f"color:{color}; border:1px solid {color}; border-radius:9px; padding:0 10px; background:rgba(0,0,0,45);")
        quick.clicked.connect(lambda checked=False, target=section: owner._jump_to_settings_section(target))
        quick_row.addWidget(quick, 0, Qt.AlignLeft)
    quick_row.addStretch()
    general_layout.addLayout(quick_row)

    palette_tile, palette_layout = make_tile()
    palette_row = QHBoxLayout()
    palette_title = QLabel("Акценты прозрачности")
    palette_title.setStyleSheet("font-size:12px; font-weight:700;")
    palette_row.addWidget(palette_title)
    palette_row.addStretch()
    for color in ("#00AAFF", "#24B59F", "#2675DB", "#6240E8", "#C64C91", "#DCE8EB"):
        swatch = QToolButton()
        swatch.setFixedSize(28, 28)
        swatch.setCursor(Qt.CursorShape.PointingHandCursor)
        swatch.setStyleSheet(
            f"QToolButton {{ background:{color}; border:none; border-radius:14px; }}"
            f"QToolButton:hover {{ border:2px solid #eef5f7; }}"
        )
        swatch.clicked.connect(lambda checked=False, value=color: owner._set_glass_tint(value))
        palette_row.addWidget(swatch)
    palette_button = QPushButton("ВЫБРАТЬ")
    palette_button.clicked.connect(lambda: owner.pick_glass_tint())
    palette_row.addWidget(palette_button)
    palette_layout.addLayout(palette_row)
    general_layout.addWidget(palette_tile)
    general_layout.addStretch(1)
    return general_page
