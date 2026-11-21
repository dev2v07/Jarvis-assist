"""Jarvis visual theme: accent, glass surfaces and widget QSS."""

from __future__ import annotations

import math

from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *


def apply_theme(owner):

            accent = owner.accent_hex
            accent_hover = owner.accent_color.lighter(120).name()
            accent_rgb = owner.accent_color.getRgb()[:3]
            accent_soft = f"rgba({accent_rgb[0]},{accent_rgb[1]},{accent_rgb[2]},0.12)"
            tint = QColor(owner.visual_settings.get("glass_tint", "#00AAFF"))
            tint_rgb = tint.getRgb()[:3] if tint.isValid() else (0, 170, 255)
            glass_rgb = tuple(round(base * 0.68 + component * 0.32) for base, component in zip((12, 18, 24), tint_rgb))
            if owner.visual_settings.get("glass_enabled", True):
                container_background = (
                    "qlineargradient(x1:0,y1:0,x2:1,y2:1,"
                    f"stop:0 rgba({glass_rgb[0]},{glass_rgb[1]},{glass_rgb[2]},220),"
                    f"stop:0.35 rgba({max(0, glass_rgb[0]-5)},{max(0, glass_rgb[1]-5)},{max(0, glass_rgb[2]-5)},220),"
                    f"stop:0.65 rgba({max(0, glass_rgb[0]-9)},{max(0, glass_rgb[1]-9)},{max(0, glass_rgb[2]-9)},230),"
                    f"stop:1 rgba({glass_rgb[0]+8},{glass_rgb[1]+8},{glass_rgb[2]+8},220))"
                )
            else:
                container_background = "rgba(15,15,20,245)"

            stylesheet = ("""

    #container{

    border-radius:30px;

    background:__JARVIS_CONTAINER_BACKGROUND__;

    border:1px solid rgba(255,255,255,40);

    }

    #container[widgetMode="true"]{
    background:transparent;
    border:none;
    }

    #title{
    font-size:20px;
    font-weight:bold;
    color:#2E89FF;
    }

    #tandemFooter{
    color:#ffffff;
    font-size:12px;
    padding:3px 16px 7px 16px;
    }

    #tandemFooter:hover{
    color:#00EBF5;
    }

    QListWidget {
    background: transparent;
    color: #FFFFFF;
    border: none;
    outline: none;
    }

    #menu{
    background: transparent;
    border: none;
    outline: none;
    }

    #settingsNavigation{
    background: rgba(10,12,18,90);
    border: 1px solid rgba(255,255,255,35);
    border-radius: 12px;
    padding: 6px;
    outline: none;
    }

    #settingsNavigation::item{
    color: rgba(255,255,255,190);
    padding: 10px 8px;
    margin: 2px 0;
    border-radius: 8px;
    }

    #settingsNavigation::item:selected{
    background: #00aef0;
    color: #FFFFFF;
    }

    #menu::item{
    height:44px;
    color:white;
    padding-left:14px;
    border-radius:10px;
    }

    #menu::item:selected{
    background:#2E89FF;
    color:#111111;
    }

    #menu::item:hover{
    background:#2E89FF;
    color:white;
    }

    #hudPanelTop{
    background:transparent;
    border:1px solid transparent;
    border-radius:4px;
    color:#FFFFFF;
    font-size:8px;
    padding:1px 4px;
    }

    #hudPanelTop:hover{
    background:transparent;
    border:1px solid transparent;
    color:#FFFFFF;
    }

    #hudPanelIcon{
    background:transparent;
    border:1px solid transparent;
    border-radius:6px;
    }

    #hudPanelIcon:hover{
    background:transparent;
    border:1px solid transparent;
    }

    #hudPanelTop:focus,
    #hudPanelIcon:focus{
    background:transparent;
    border:1px solid transparent;
    outline:none;
    }

    #chatList{
    background: transparent;
    border: none;
    outline: none;
    }

    #chatList::item{
    color:white;
    padding:0;
    margin:0;
    border:none;
    background:transparent;
    }

    #chatList::item:selected{
    background:transparent;
    }

    #chatList::item:hover{
    background:transparent;
    }

    #chatItem{
    border-radius:8px;
    background:transparent;
    }

    #chatItem:hover{
    background: rgba(255,255,255,0.05);
    }

    #techTool{
    background:transparent;
    border:none;
    padding:0;
    }

    #techTool:hover{
    background:transparent;
    border:none;
    }

    QPushButton{
    border:none;
    }

    QPushButton:hover{
    color:white;
    }                                                      

    #miniCard{
    border:1px solid rgba(255,255,255,40);
    border-radius:10px;
    background:rgba(255,255,255,0.08);
    }

    #profileCard{
    border:1px solid rgba(255,255,255,45);
    border-radius:10px;
    background:rgba(255,255,255,0.08);
    text-align:left;
    }

    #profileCard:hover{
    border:1px solid #2E89FF;
    background:rgba(0,235,245,0.12);
    }

    #profileCardName{
    color:#FFFFFF;
    font-size:14px;
    font-weight:bold;
    }

    #profileCardUsername{
    color:rgba(255,255,255,160);
    font-size:11px;
    }

    QCheckBox::indicator:checked{
    background:#2E89FF;
    }       

    QLabel{
    color:#FFFFFF;
    }

    QCheckBox, QRadioButton, QGroupBox{
    color:#FFFFFF;
    }

    QComboBox{
    color:#f0f4f8;
    background:rgba(4,10,18,180);
    border:1px solid rgba(255,255,255,55);
    border-radius:8px;
    padding:4px 8px;
    }

    QComboBox QAbstractItemView{
    color:#f0f4f8;
    background:#171b24;
    selection-background-color:#00aaff;
    selection-color:#071116;
    }

    #settingsTitle{
    font-size:22px;
    font-weight:bold;
    color:#FFFFFF;
    }

    #settingsCard{
    background:rgba(10,12,18,118);
    border:1px solid rgba(255,255,255,35);
    border-radius:24px;
    }

    QFrame#settingsGlassTile{
    background:rgba(8,12,14,185);
    border:1px solid rgba(255,255,255,28);
    border-radius:14px;
    }

    QFrame#settingsGlassTile QLabel { color:#dce8eb; }
    QFrame#settingsGlassTile QLabel[role="hint"] { color:#71858b; font-size:10px; }
    QFrame#settingsGlassTile QPushButton {
    min-height:28px; padding:0 12px; border-radius:9px;
    color:#dce8eb; background:__SETTINGS_ACCENT_SOFT_18__;
    border:1px solid #00aaff;
    }
    QFrame#settingsGlassTile QPushButton:hover { background:__SETTINGS_ACCENT_SOFT_38__; }
    QFrame#settingsGlassTile QComboBox {
    min-height:26px; padding:0 8px; color:#dce8eb;
    background:transparent; border:none;
    }
    QFrame#settingsGlassTile QSlider::groove:horizontal {
    height:1px; background:rgba(220,232,235,150);
    }
    QFrame#settingsGlassTile QSlider::handle:horizontal {
    width:12px; height:12px; margin:-6px 0;
    border-radius:6px; background:#00aaff; border:none;
    }

    #capabilityGrid { background:transparent; border:none; }
    #capabilityCard {
    text-align:left;
    padding:0;
    background:rgba(8,12,14,185);
    border:1px solid rgba(166,242,242,33);
    border-radius:14px;
    }
    #capabilityCardTitle { color:#dcecf4; font-size:14px; font-weight:700; }
    #capabilityCardStatus { color:#71858b; font-size:10px; font-weight:400; }
    #capabilityCardImageSlot, #capabilityCardImage { background:transparent; border:none; }
    #capabilityCard:hover {
    background:rgba(0,170,255,24);
    border:1px solid #00aaff;
    }
    #capabilityCard[available="true"] { border:1px solid rgba(0,170,255,165); }
    #capabilityCard[available="true"] #capabilityCardStatus { color:#00aaff; }

    #settingsScroll, #settingsScrollViewport, #settingsContent {
    background: transparent;
    border: none;
    }

    #settingsCardTitle{
    font-size:18px;
    font-weight:bold;
    color:#eef5f7;
    }

    #settingsHint{
    color:#73909a;
    font-size:11px;
    }

    #historyList, #historyListViewport{
    background:transparent;
    border:none;
    }

    QWidget#historyRow{
    background:rgba(8,12,14,185);
    border:1px solid rgba(166,242,242,33);
    border-radius:14px;
    }

    QWidget#historyRow:hover,
    QWidget#historyRow[active="true"]{
    background:rgba(0,170,255,24);
    border:1px solid #00aaff;
    }

    #historyRefresh{
    background:transparent;
    border:1px solid #00aaff;
    border-radius:9px;
    color:#dcecf4;
    padding:3px 16px;
    font-weight:600;
    }

    #historyRefresh:hover{
    background:rgba(0,170,255,35);
    }

    #settingsPage QLabel,
    #settingsPage QCheckBox,
    #settingsPage QRadioButton,
    #settingsPage QGroupBox,
    #settingsPage QFormLabel{
    color:#FFFFFF;
    }

    #settingsPage QPushButton{
    background:transparent;
    color:#dcecf4;
    border:1px solid #00aaff;
    border-radius:9px;
    min-height:34px;
    max-width:280px;
    padding:3px 16px;
    font-weight:600;
    }

    #settingsPage QPushButton:hover{ background:rgba(0,170,255,35); }
    #settingsPage QPushButton:pressed{ background:rgba(0,170,255,60); }
    #settingsPage QPushButton:disabled{
    color:rgba(220,236,244,115);
    border-color:rgba(0,170,255,90);
    background:rgba(0,170,255,12);
    }

    #settingsPage QPlainTextEdit{
    background:rgba(4,10,18,180);
    color:#FFFFFF;
    border:1px solid rgba(255,255,255,55);
    border-radius:8px;
    }

    #providerModelsPanel{
    background:rgba(10,12,18,118);
    border:1px solid rgba(255,255,255,35);
    border-radius:24px;
    }

    #providerModelsTitle{
    font-size:20px;
    font-weight:700;
    color:#f0f4f8;
    }

    #providerModelsSubtitle{
    font-size:12px;
    color:#8c9baa;
    }

    #providerSaved, #providerConfigure, #providerAction{
    background:transparent;
    border:1px solid #00aaff;
    border-radius:9px;
    color:#dcecf4;
    font-weight:600;
    }

    #providerSaved{
    color:#00aaff;
    }

    #providerSaved:disabled{
    color:#00aaff;
    }

    #providerConfigure:hover, #providerAction:hover{
    background:rgba(0,170,255,35);
    }

    #providerModelCard{
    background:rgba(0,0,0,61);
    border:1px solid rgba(166,242,242,33);
    border-radius:13px;
    }

    #providerModelCard[active="true"]{
    border:1px solid #00aaff;
    }

    #providerModelName{
    font-size:14px;
    font-weight:700;
    color:#f0f4f8;
    }

    #providerModelValue{
    font-size:12px;
    color:#8c9baa;
    }

    #providerModelToggle{
    background:rgba(0,0,0,0);
    border:1px solid rgba(0,170,255,120);
    border-radius:14px;
    padding:0 6px;
    color:#00aaff;
    font-size:11px;
    font-weight:700;
    }

    #providerModelToggle:checked{
    background:#e4edf1;
    color:#00aaff;
    }

    #providerModelToggle::indicator{
    width:0px;
    height:0px;
    }

    #chatFrame{

    border-radius:30px;
    border:1px solid rgba(255,255,255,40);

    background:qlineargradient(
    x1:0,y1:0,
    x2:1,y2:1,
    stop:0 rgba(30,30,35,220),
    stop:0.3 rgba(20,20,25,220),
    stop:0.7 rgba(15,15,20,230),
    stop:1 rgba(35,35,40,220)
    );

    }

    #chatWebSurface,
    #jarvisChatWebView{
    background:#121212;
    border:none;
    }

    #chatHeader{
    background:rgba(24,28,34,0.72);
    border:1px solid rgba(255,255,255,35);
    border-radius:12px;
    }

    #chatAvatar{
    background:#00EBF5;
    color:#071018;
    border-radius:20px;
    font-size:18px;
    font-weight:bold;
    }

    #chatTitle{
    color:#FFFFFF;
    font-size:15px;
    font-weight:600;
    }

    #chatSubtitle{
    color:rgba(255,255,255,150);
    font-size:11px;
    }

    #chatSettingsBtn{
    background:transparent;
    border:none;
    border-radius:7px;
    padding:6px;
    }

    #chatSettingsBtn:hover{
    background:rgba(0,235,245,0.16);
    }

    QLineEdit{
    background:rgba(4,10,18,180);
    color:#f0f4f8;
    border:1px solid rgba(255,255,255,55);
    border-radius:10px;
    padding:5px 10px;
    }

    QSpinBox, QPlainTextEdit, QTextEdit{
    background:rgba(4,10,18,180);
    color:#f0f4f8;
    border:1px solid rgba(255,255,255,55);
    border-radius:8px;
    padding:5px;
    }

    QPushButton{
    background:#2E89FF;
    border:none;
    border-radius:8px;
    color:white;
    }

    QPushButton:hover{
    background:#4aa0ff;
    }

    #closeBtn{
    background:#ff4d4d;
    }

    #closeBtn:hover{
    background:#ff2c2c;
    }

    #jarvisStart{
    color:rgba(235,250,255,245);
    font-size:26px;
    font-weight:bold;
    letter-spacing:3px;
    border-radius:75px;
    border:1px solid rgba(220,250,255,180);
    background:qradialgradient(
    cx:0.5, cy:0.42, radius:0.62,
     stop:0 rgba(220,250,255,235),
     stop:0.34 rgba(90,190,230,220),
     stop:0.72 rgba(25,70,100,235),
     stop:1 rgba(8,18,28,245)
    );
    }

    #jarvisStart:hover{
    border:2px solid rgba(235,255,255,230);
    background:qradialgradient(
    cx:0.5, cy:0.42, radius:0.62,
     stop:0 rgba(240,255,255,245),
     stop:0.34 rgba(80,210,255,230),
     stop:1 rgba(8,18,28,245)
    );
    }

    #jarvisStart:focus{
    outline:none;
    }

    #jarvisStart[active="true"]{
    color:#bdf7ff;
    border:2px solid rgba(0,220,255,235);
    background:qradialgradient(
    cx:0.5, cy:0.42, radius:0.62,
     stop:0 rgba(235,255,255,245),
     stop:0.32 rgba(0,210,255,235),
     stop:1 rgba(5,35,55,248)
    );
    }


    QCheckBox::indicator{
    width:40px;
    height:22px;
    border-radius:11px;
    background:#444;
    }

    /* Provider cards follow the Figma outline controls, after the global button
       and checkbox rules so they cannot be overridden by the app theme. */
    #providerModelsPanel #providerConfigure,
    #providerModelsPanel #providerAction,
    #providerModelsPanel #providerSaved{
    background:transparent;
    border:1px solid #00aaff;
    border-radius:9px;
    color:#dcecf4;
    }

    #providerModelsPanel #providerConfigure:hover,
    #providerModelsPanel #providerAction:hover{
    background:rgba(0,170,255,35);
    }

    #providerModelsPanel #providerSaved,
    #providerModelsPanel #providerSaved:disabled{
    color:#00aaff;
    }

    #providerModelsPanel #providerModelToggle{
    width:69px;
    height:28px;
    padding:0 6px;
    border:1px solid #00aaff;
    border-radius:14px;
    background:transparent;
    color:#00aaff;
    }

    #providerModelsPanel #providerModelToggle:checked{
    background:#e4edf1;
    color:#00aaff;
    }

    #providerModelsPanel #providerModelToggle::indicator{
    width:22px;
    height:22px;
    border:none;
    border-radius:11px;
    background:#00aaff;
    }

    #providerModelsPanel #providerModelToggle:checked::indicator{
    background:#00aaff;
    }

    """.replace("#2E89FF", accent)
            .replace("#4aa0ff", accent_hover)
            .replace("#00aef0", accent)
            .replace("#00aaff", accent)
            .replace("#00EBF5", accent)
            .replace("rgba(0,235,245,0.12)", accent_soft)
            .replace("#FFFFFF", owner.text_color_hex)
            .replace("__SETTINGS_ACCENT_SOFT_18__", f"rgba({accent_rgb[0]},{accent_rgb[1]},{accent_rgb[2]},18)")
            .replace("__SETTINGS_ACCENT_SOFT_38__", f"rgba({accent_rgb[0]},{accent_rgb[1]},{accent_rgb[2]},38)")
            .replace(
                "__JARVIS_CONTAINER_BACKGROUND__",
                 "transparent" if getattr(owner, "widget_mode", False) else container_background,
            ))
            owner.setStyleSheet(stylesheet)

            if hasattr(owner, "chat_avatar"):
                owner.chat_avatar.setStyleSheet(
                    f"background:{accent}; color:#071018; border-radius:20px; "
                    "font-size:18px; font-weight:bold;"
                )

            if hasattr(owner, "chats_list"):
                owner.chats_list.setStyleSheet(f"""
                    QListWidget#chatList, QListWidget#pinnedChatList {{
                        background: transparent;
                        border: none;
                        outline: none;
                    }}
                    QListWidget#historyList {{
                        background: transparent;
                        border: none;
                        outline: none;
                    }}
                    QListWidget#chatList::item, QListWidget#pinnedChatList::item {{
                        color: {owner.text_color_hex};
                        padding: 0;
                        margin: 0;
                        border: none;
                        background: transparent;
                    }}
                    QListWidget#chatList::item:selected,
                    QListWidget#chatList::item:hover,
                    QListWidget#pinnedChatList::item:selected,
                    QListWidget#pinnedChatList::item:hover {{
                        background: transparent;
                        border: none;
                        outline: none;
                    }}
                    QListWidget#historyList::item,
                    QListWidget#historyList::item:selected,
                    QListWidget#historyList::item:hover {{
                        background: transparent;
                        border: none;
                        outline: none;
                        padding: 0;
                    }}
                    QLabel#chatSectionLabel {{
                        color: {owner.accent_hex};
                        font-size: 11px;
                        font-weight: 600;
                        padding-left: 2px;
                    }}
                    QScrollBar:vertical {{
                        width: 4px;
                        background: transparent;
                        margin: 0;
                    }}
                    QScrollBar::handle:vertical {{
                        min-height: 22px;
                        background: {owner.accent_hex};
                        border-radius: 2px;
                    }}
                    QScrollBar::handle:vertical:hover {{ background: {accent_hover}; }}
                    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
                    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
                        height: 0;
                        background: transparent;
                    }}
                """)

            if hasattr(owner, "settings_nav"):
                owner.settings_nav.setStyleSheet(f"""
                    QListWidget#settingsNavigation {{
                        background: rgba(10,12,18,90); border: 1px solid rgba(255,255,255,35);
                        border-radius: 12px; padding: 6px; outline: none;
                    }}
                    QListWidget#settingsNavigation::item {{
                        color: rgba(255,255,255,190); padding: 10px 8px; margin: 2px 0; border-radius: 8px;
                    }}
                    QListWidget#settingsNavigation::item:selected {{ background: {accent}; color: #FFFFFF; }}
                """)

            if hasattr(owner, "general_page"):
                if hasattr(owner, "glass_enabled_check"):
                    owner.glass_enabled_check.set_accent_color(accent)
                owner._refresh_font_choice_state()

            if getattr(owner, "game_window", None) is not None and hasattr(owner, "game_panel"):
                # Accent/theme changes must reach the already-open GAME window.
                owner._apply_game_accent()

            owner._refresh_start_button_style()
