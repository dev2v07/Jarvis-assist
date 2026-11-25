import sys
import requests
import os
import math
import ctypes
import subprocess
import webbrowser
import json
import winsound
import html
import re
try:  # Windows-only registry scan for standalone game installs.
    import winreg
except ImportError:  # pragma: no cover - non-Windows fallback
    winreg = None
import uuid
import threading
import time
from datetime import datetime
from pathlib import Path

# QtWebEngine on this Windows host fails in the DirectComposition/GPU path
# (CrBrowserMain access violation). Keep the chat WebEngine on the stable
# software compositor unless the user explicitly overrides the environment.
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu --disable-gpu-compositing")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

from app.paths import BASE_DIR
from app.settings_store import open_ui_settings
from app.network import (
    NetworkOperationBridge,
    NetworkOperationWorker,
    short_model_list,
    start_network_operation,
)


def resolve_commands_path():
    """Resolve commands.yaml for source and one-dir/frozen builds.

    PyInstaller used to create a directory named commands.yaml when the
    destination omitted the directory separator.  Accept both layouts so the
    settings page never tries to read a directory as UTF-8 text.
    """
    base = Path(BASE_DIR).parent
    candidates = [
        base / "backend" / "voice_engine" / "commands.yaml",
        base / "backend" / "voice_engine" / "commands.yaml" / "commands.yaml",
        Path(BASE_DIR) / ".." / "backend" / "voice_engine" / "commands.yaml",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[0]
sys.path.append(BASE_DIR)
BACKEND_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "backend"))
if BACKEND_DIR not in sys.path:
    sys.path.append(BACKEND_DIR)

from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from toggle_switch import ToggleSwitch
from jarvis_hud import JarvisHUD
from chat_composer import ChatComposer
from voice_mode_overlay import VoiceModeOverlay
from api_errors import (
    InvalidResponseError,
    classify_api_error,
    http_status_message,
    parse_json_object,
)
from app.diagnostics import ui_trace as _ui_trace
from features.chat.runtime_delta import RuntimeDeltaWorker
from features.chat.dialogs import (
    JarvisChatProfileDialog,
    JarvisChatSettingsDialog,
    NativeVideoDialog,
)
from features.chat.bridge import JarvisChatBridge
from features.chat.controller import ChatControllerMixin
from features.weather.controller import WeatherMixin
from features.hud.controller import HudMixin
from features.game.controller import GameMixin
from features.navigation.controller import NavigationMixin
from features.chat.sessions import ChatSessionsMixin
from features.voice.controller import VoiceMixin
from features.window.lifecycle import WindowLifecycleMixin
from features.chat.widgets import ChatItemWidget, MessageBubble, OpaqueWebSurface
from features.capabilities.card import CapabilityCard
from features.assistant.start_button import StartButton
from features.hud.buttons import AnimatedPanelIconButton, RotatablePanelButton, TechActionButton
from app.navigation import CurrentPageStack
from features.settings.glass import GlassPreferencesDialog
from features.settings.provider_dialog import AIProviderDialog
from features.settings.switch import ProviderSwitch
from features.voice.dictation import VoiceDictationWorker
from features.voice.status_client import VoiceStatusClient
from features.voice.widget import FloatingVoiceStatusWidget
from features.weather.dialogs import WeatherLayoutEditorDialog, WeatherSettingsDialog
from features.weather.widgets import FloatingWeatherWidget, WeatherCardFrame
from features.desktop_widgets import DesktopWidgetManager
from features.iron.dialog import WidgetSettingsDialog
from features.game.window import GameCoachWindow, GameHeaderBar
from profile_dialog import UserProfileDialog
from account.application.account_coordinator import AccountCoordinator
from account.infrastructure.persistent_store import AccountStoreError
from services.storage_registry import (
    migrate_legacy_account_state,
    resolve_backend_root,
    resolve_storage_paths,
)
from account_ui import AccountCenterDialog
from autostart import is_enabled as windows_autostart_enabled, set_enabled as set_windows_autostart

from PySide6.QtWidgets import *
from PySide6.QtCore import *
from PySide6.QtGui import *

print(os.path.join(BASE_DIR, "assets", "jarvis_off.png"))

from app.api import API_ROOT, API_URL
STARTUP_DIAGNOSTIC_WAV = os.path.abspath(os.path.join(
    BASE_DIR, "..", "backend", "voice_engine", "sound",
    "Начинаю диагностику системы (второй).wav"
))


TECH_FONT_FILES = {
    "Good Times": "GOODTIME.ttf",
    "Imagine font": "imagine_font.ttf",
    "HandelGotD": "HandelGotD.ttf",
    "Nasalization": "nasaliza.ttf",
    "BitDust Two": "bitdust2.ttf",
}

from features.hud.panels import (
    HUD_BOTTOM_PANEL_BUTTONS,
    HUD_PANEL_DEFAULT_ANGLES,
    HUD_TOP_PANEL_BUTTONS,
    HUD_TOP_PANEL_FONT_SIZES,
    PANEL_ASSIGNMENT_KEYS,
    TECH_ACTION_BUTTONS,
)


class JarvisUI(QWidget, ChatControllerMixin, WeatherMixin, HudMixin, GameMixin, NavigationMixin, WindowLifecycleMixin, ChatSessionsMixin, VoiceMixin):

    def __init__(self):
        super().__init__()

        self.setWindowTitle("Jarvis Assist")
        self.setWindowIcon(QIcon(os.path.join(BASE_DIR, "assets", "jarvis.ico")))
        self._normal_window_size = QSize(1280, 850)
        self.resize(self._normal_window_size)
        self.setMinimumSize(1000, 800)
        self.setWindowFlags(Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)

        self.ui_settings = open_ui_settings()
        # Tray lifecycle is attached by main() after the window exists.
        self._tray_manager = None
        self._force_exit = False
        self._shutdown_started = False
        # Functional GAME MODE state is separate from the existing TECH-A
        # visual mode; the sector handler updates both together.
        self._game_mode_active = False
        self.game_window = None
        self._game_chat_id = str(self.ui_settings.value("game_chat_id", "") or "")
        self._game_name = str(self.ui_settings.value("game_name", "") or "")
        self._game_history_generation = 0
        self._game_request_in_flight = False
        self._game_pending_message = ""
        self._game_session_ready = False
        self._account_coordinator = None
        try:
            account_root = resolve_storage_paths().account_state.parent
            migrate_legacy_account_state(
                account_root,
                [
                    Path(sys.executable).resolve().parent / "backend" / "data" / "account_system" / "account_state.sqlite3",
                    resolve_backend_root() / "data" / "account_system" / "account_state.sqlite3",
                    Path(BACKEND_DIR) / "data" / "account_system" / "account_state.sqlite3",
                ],
            )
            self._account_coordinator = AccountCoordinator.local_default(account_root)
        except (AccountStoreError, OSError, ValueError, TypeError):
            # Account integration is optional; Local Mode must still start.
            self._account_coordinator = None
        self._sync_authenticated_email_to_profile()
        # Keep the launch/normal geometry as the authoritative restore target.
        # Native maximize/fullscreen notifications must never replace it with
        # the expanded screen rectangle.
        self._launch_geometry = QRect(self.geometry())
        self._normal_geometry = QRect(self._launch_geometry)
        self._fullscreen_mode = False
        self._fullscreen_geometry_mode = False
        self.visual_settings = {
            "window_opacity": int(self.ui_settings.value("window_opacity", 100)),
            "transparent_background": self.ui_settings.value(
                "transparent_background", True, type=bool
            ),
            "glass_enabled": self.ui_settings.value("glass_enabled", True, type=bool),
            # factory theme = owner's accepted look: black glass, #00aaff accent
            "glass_tint": str(self.ui_settings.value("glass_tint", "#000000")),
        }
        if not QColor(self.visual_settings["glass_tint"]).isValid():
            self.visual_settings["glass_tint"] = "#000000"
        self.hardware_settings = {
            "audio_input_device": int(self.ui_settings.value("audio_input_device", -1)),
            "video_input_device": int(self.ui_settings.value("video_input_device", 0)),
        }
        self.startup_widget_mode = self.ui_settings.value("startup_widget_mode", True, type=bool)
        # Calibration profiles are kept separately so fullscreen calibration
        # cannot overwrite the accepted widget-mode layout.
        self.panel_calibration_profile = (
            "fullscreen" if "--fullscreen" in sys.argv else "widget"
        )
        self.setAttribute(
            Qt.WA_TranslucentBackground,
            self.visual_settings["transparent_background"],
        )
        self.widget_settings = self.load_widget_settings()
        self.status_widget = FloatingVoiceStatusWidget(self)
        self.desktop_widgets = DesktopWidgetManager(self)
        self.panel_calibration_mode = "--calibrate-panels" in sys.argv
        self._panel_drag = None
        self.tech_font_families = self.register_tech_fonts()
        self.active_font_family = self.ui_settings.value(
            "font_family",
            self.tech_font_families.get("Good Times", "Arial"),
        )
        stored_accent = self.ui_settings.value("accent_color", "#00aaff")
        self.accent_color = QColor(stored_accent)
        if not self.accent_color.isValid():
            self.accent_color = QColor("#00aaff")
        self.accent_hex = self.accent_color.name()
        stored_text_color = self.ui_settings.value("font_color", "#ffffff")
        self.text_color = QColor(stored_text_color)
        if not self.text_color.isValid():
            self.text_color = QColor("#ffffff")
        self.text_color_hex = self.text_color.name()
        QApplication.instance().setFont(QFont(self.active_font_family, 10))

        self.oldPos = None
        self.setWindowOpacity(self.visual_settings["window_opacity"] / 100.0)

        self._network_jobs = []
        self._sessions_read_pending = False
        self._sessions_reload_requested = False
        self._session_ops_pending = set()
        self._voice_toggle_pending = False
        self._voice_chat_toggle_pending = False
        self._voice_chat_id = ""
        self._media_download_pending = set()
        self._unread_chat_ids = set()
        self._recent_chat_activity = {}
        self._recent_chat_sequence = 0
        self._last_voice_activity_turn = ""
        self._chat_model_generation = 0
        self._history_sessions_generation = 0
        self._chat_history_generation = 0
        self._displayed_chat_id = None
        self._weather_generation = 0
        self._chat_request_in_flight = False
        self._runtime_delta_generation = 0
        self._closing_after_jobs = False

        self.build_ui()
        self._apply_visual_mode(False)
        self.voice_orb_calibration_mode = "--calibrate-voice-orb" in sys.argv
        if self.voice_orb_calibration_mode:
            # Calibration is a visual-only mode: show the existing Voice Mode
            # overlay without starting microphone/backend voice capture.
            self.startup_widget_mode = False
        self.voice_mode_overlay = VoiceModeOverlay(
            Path(BASE_DIR) / "assets" / "CHAT",
            self.chat_frame,
        )
        self.voice_mode_overlay.set_orb_host(self, self.chat_frame)
        self.voice_mode_overlay.set_calibration_mode(self.voice_orb_calibration_mode)
        self.voice_mode_overlay.stop_requested.connect(self.stop_voice_chat_from_composer)
        # Keep a final HUD-only mouse fallback above decorative child layers.
        # It is removed on close and is restricted to the fixed HUD canvas.
        QApplication.instance().installEventFilter(self)
        self.current_chat_id = "default"
        self.status_widget.refresh_style()
        self.restore_status_widget_position()
        self.apply_status_widget_settings()
        self.apply_application_font()
        QTimer.singleShot(900, self.play_startup_diagnostic)

        self.menu.currentRowChanged.connect(self.on_menu_row_changed)
        self.menu.itemClicked.connect(self.on_menu_item_clicked)
        self.menu.setCurrentRow(0)
        if self.startup_widget_mode:
            QTimer.singleShot(0, self.toggle_widget_mode)

        self.load_weather()
        if self.widget_settings.get("weather_detached_visible", False):
            QTimer.singleShot(350, self.open_detached_weather)
        QTimer.singleShot(400, self.desktop_widgets.restore)

        if self.panel_calibration_mode:
            self.assistant_label.setText("КАЛИБРОВКА ПАНЕЛЕЙ: перетащите иконки мышью")

        self.weather_timer = QTimer()
        self.weather_timer.timeout.connect(self.load_weather)
        self.weather_timer.start(600000)
        self._weather_retry_timer = QTimer(self)
        self._weather_retry_timer.setSingleShot(True)
        self._weather_retry_timer.timeout.connect(self.load_weather)
        self._weather_retry_count = 0

        self.voice_status_client = VoiceStatusClient(API_ROOT, self)
        self.voice_status_client.status_received.connect(self._apply_voice_status)
        self.voice_status_client.failed.connect(self._voice_status_failed)
        self.voice_status_timer = QTimer(self)
        self.voice_status_timer.timeout.connect(self.refresh_voice_status)
        # Voice phases are short-lived (especially WAV/TTS playback); polling
        # faster prevents the overlay from missing the real speaking window.
        self.voice_status_timer.start(350)
        if self.voice_orb_calibration_mode:
            QTimer.singleShot(900, self._open_voice_orb_calibration)
        self._voice_autostart_enabled = False
        self._voice_autostart_attempts = 0
        self._microphone_enabled = True
        QTimer.singleShot(250, self.sync_voice_model)
        QTimer.singleShot(0, self._initialize_voice_idle)

        # hover отслеживание
        self.chats_list.setMouseTracking(True)
        self.chats_list.viewport().setMouseTracking(True)
        self.chats_list.viewport().installEventFilter(self)

    def play_startup_diagnostic(self):
        """Play the optional local startup phrase without blocking the UI."""
        enabled = self.ui_settings.value("startup_diagnostic_enabled", True, type=bool)
        if getattr(self, "_onboarding_active", False):
            # first start: activation and the guided tour speak; this phrase
            # would cut them off (one PlaySound channel)
            return
        if enabled and os.path.isfile(STARTUP_DIAGNOSTIC_WAV):
            winsound.PlaySound(
                STARTUP_DIAGNOSTIC_WAV,
                winsound.SND_FILENAME | winsound.SND_ASYNC,
            )

    def load_widget_settings(self):
        default = {
            "status_widget_enabled": True,
            "weather_detached_visible": False,
            "weather_detached_size": "medium",
            "status_widget_position": {},
            "status_widget_size": "medium",
            "layers": {
                "BG1": True, "BG2/BG000": True, "BG3": True, "BG4": True,
                "BG5": True, "BG6": True, "ROTATOR 1": True, "ROTATOR 2": True,
            },
            "metrics": {"CPU": True, "RAM": True, "GPU": True, "DISK": True},
            "actions": {key: key for key in PANEL_ASSIGNMENT_KEYS},
            "targets": {},
            "motion": {
                "rotator_1_size": 100, "rotator_2_size": 100, "bg000_size": 100,
                "rotator_1_seconds": 75, "rotator_2_seconds": 125, "bg000_seconds": 40,
            },
            "datetime": {
                "time_format": "%H:%M", "time_size": 14,
                "date_format": "ORDINAL", "date_size": 8,
            },
            "weather": {
                "card_width": 220, "card_height": 110,
                "city_font": 14, "temp_font": 16, "desc_font": 12,
                "icon_size": 64,
                "city_x": 12, "city_y": 8, "city_w": 92, "city_h": 24,
                "temp_x": 12, "temp_y": 42, "temp_w": 92, "temp_h": 28,
                "desc_x": 12, "desc_y": 82, "desc_w": 108, "desc_h": 24,
                "icon_x": 144, "icon_y": 23, "icon_w": 64, "icon_h": 64,
            },
            "scale_labels": json.loads(json.dumps(JarvisHUD.SCALE_LABEL_DEFAULTS)),
            # factory = owner's accepted calibration (24.11.2026)
            "cpu_dots": {"x": 370, "y": 347, "size": 190, "scale": 60, "opacity": 100, "brightness": 100, "glow": 20},
            "panel_positions": {
                key: {"x": position[0], "y": position[1], "angle": HUD_PANEL_DEFAULT_ANGLES.get(key, 0)}
                for key, position in {**HUD_TOP_PANEL_BUTTONS, **HUD_BOTTOM_PANEL_BUTTONS}.items()
            },
            "panel_positions_by_mode": {},
        }
        raw = self.ui_settings.value("widget_settings", "")
        if not raw:
            return default
        try:
            saved = json.loads(raw)
            for group in (
                "layers", "metrics", "actions", "targets", "motion", "datetime", "weather",
                "scale_labels", "cpu_dots",
            ):
                default[group].update(saved.get(group, {}))
            if "status_widget_enabled" in saved:
                default["status_widget_enabled"] = bool(saved["status_widget_enabled"])
            default["weather_detached_visible"] = bool(saved.get("weather_detached_visible", False))
            default["weather_detached_size"] = saved.get("weather_detached_size", "medium")
            default["status_widget_position"] = saved.get("status_widget_position", {})
            default["status_widget_size"] = saved.get("status_widget_size", "medium")
            if isinstance(saved.get("desktop_widgets"), dict):
                default["desktop_widgets"] = saved["desktop_widgets"]
            default["panel_positions"].update(saved.get("panel_positions", {}))
            saved_profiles = saved.get("panel_positions_by_mode", {})
            if isinstance(saved_profiles, dict):
                for profile, positions in saved_profiles.items():
                    if isinstance(positions, dict):
                        default["panel_positions_by_mode"][profile] = positions
            # Preserve the previously accepted widget profile when opening
            # older settings that only had the legacy top-level map.
            default["panel_positions_by_mode"].setdefault(
                "widget", json.loads(json.dumps(default["panel_positions"]))
            )
        except (TypeError, ValueError, json.JSONDecodeError):
            pass
        return default

    def restore_status_widget_position(self):
        """Restore the floating status overlay position or place it top-right."""
        position = self.widget_settings.get("status_widget_position", {})
        if isinstance(position, dict) and {"x", "y"}.issubset(position):
            x, y = int(position["x"]), int(position["y"])
            screen = QApplication.primaryScreen()
            available = screen.availableGeometry() if screen else QRect(0, 0, 1280, 850)
            x = max(available.left(), min(x, available.right() - self.status_widget.width()))
            y = max(available.top(), min(y, available.bottom() - self.status_widget.height()))
            self.status_widget.move(x, y)
            return
        screen = QApplication.primaryScreen()
        available = screen.availableGeometry() if screen else QRect(0, 0, 1280, 850)
        self.status_widget.move(available.right() - self.status_widget.width() - 24, available.top() + 80)

    def save_status_widget_position(self, widget):
        self.widget_settings["status_widget_position"] = {"x": widget.x(), "y": widget.y()}
        self.ui_settings.setValue("widget_settings", json.dumps(self.widget_settings, ensure_ascii=False))

    def apply_status_widget_settings(self):
        """Apply the settings checkbox without affecting the main HUD mode."""
        self.set_status_widget_size(self.widget_settings.get("status_widget_size", "medium"), persist=False)
        enabled = bool(self.widget_settings.get("status_widget_enabled", True))
        if enabled:
            self.status_widget.show()
            self.status_widget.raise_()
        else:
            self.status_widget.hide()

    def set_status_widget_size(self, size_name, persist=True):
        sizes = {
            "small": (260, 112),
            "medium": (320, 140),
            "large": (430, 190),
        }
        normalized = size_name if size_name in sizes else "medium"
        self.status_widget.setFixedSize(*sizes[normalized])
        self.widget_settings["status_widget_size"] = normalized
        if persist:
            self.ui_settings.setValue("widget_settings", json.dumps(self.widget_settings, ensure_ascii=False))

    def close_status_widget(self):
        self.widget_settings["status_widget_enabled"] = False
        self.ui_settings.setValue("widget_settings", json.dumps(self.widget_settings, ensure_ascii=False))
        self.status_widget.hide()

    def toggle_status_widget(self):
        """Toggle the floating status overlay from the HUD OUT button."""
        enabled = not self.status_widget.isVisible()
        self.widget_settings["status_widget_enabled"] = enabled
        self.ui_settings.setValue("widget_settings", json.dumps(self.widget_settings, ensure_ascii=False))
        self.apply_status_widget_settings()
        self.assistant_label.setText(
            "Окно состояния включено" if enabled else "Окно состояния выключено"
        )

    def open_widget_settings(self):
        backup_dir = Path(BASE_DIR).parent / "data" / "backups"
        try:
            backup_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            (backup_dir / f"widget_settings-{stamp}.json").write_text(
                json.dumps(self.widget_settings, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError:
            pass
        dialog = WidgetSettingsDialog(self, self.widget_settings)
        # This is a normal readable editor, not a transparent HUD overlay.
        # A translucent dialog made the calibration labels nearly invisible
        # over the desktop.
        dialog.setAttribute(Qt.WA_TranslucentBackground, False)
        dialog.setWindowOpacity(self.visual_settings["window_opacity"] / 100.0)
        dialog.setStyleSheet(self.dialog_stylesheet() + "\nQDialog { background-color: #151a21; }")
        dialog.setModal(False)
        self._widget_settings_dialog = dialog

        def apply_widget_settings(result):
            self._widget_settings_dialog = None
            if result != QDialog.DialogCode.Accepted:
                return
            self.widget_settings = dialog.values()
            self.ui_settings.setValue("widget_settings", json.dumps(self.widget_settings, ensure_ascii=False))
            self.hud.apply_widget_settings(self.widget_settings)
            self.hud.set_datetime_settings(self.widget_settings.get("datetime", {}))
            self.apply_weather_card_settings()
            self.apply_status_widget_settings()
            for key, button in getattr(self, "hud_panel_button_map", {}).items():
                button.setProperty("actionKey", self.widget_settings["actions"].get(key, key))
                button.style().unpolish(button)
                button.style().polish(button)
            self.assistant_label.setText("Настройки виджета сохранены")

        dialog.finished.connect(apply_widget_settings)
        dialog.resize(700, 820)
        screen = QApplication.primaryScreen()
        available = screen.availableGeometry() if screen else self.geometry()
        preferred_x = self.geometry().right() + 18
        dialog.move(
            min(available.right() - dialog.width() - 12, preferred_x),
            max(available.top() + 18, self.geometry().top() + 80),
        )
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()


    def open_preference_dialog(self, title, fields=(), checks=()):
        dialog = GlassPreferencesDialog(self, title, fields, checks)
        dialog.show()
        self._preference_dialog = dialog

    def open_ai_settings(self):
        existing = getattr(self, "_ai_settings_dialog", None)
        if existing is not None and existing.isVisible():
            existing.raise_()
            existing.activateWindow()
            return
        dialog = AIProviderDialog(self)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        dialog.destroyed.connect(lambda _obj=None: setattr(self, "_ai_settings_dialog", None))
        dialog.show()
        self._ai_settings_dialog = dialog

    def open_weather_settings(self):
        dialog = WeatherSettingsDialog(self)
        dialog.show()
        self._weather_settings_dialog = dialog

    def open_weather_layout_editor(self):
        dialog = WeatherLayoutEditorDialog(self, self.widget_settings.get("weather", {}))
        dialog.setStyleSheet(self.dialog_stylesheet())
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.widget_settings["weather"] = dialog.values()
            self.ui_settings.setValue("widget_settings", json.dumps(self.widget_settings, ensure_ascii=False))
            self.apply_weather_card_settings()

    def open_custom_target(self, target, source_name=None):
        """Open a user-defined URL, application or folder from a panel binding."""
        if not target:
            self.assistant_label.setText(f"Для {source_name or 'кнопки'} не задан адрес")
            return
        try:
            if target.lower().startswith(("http://", "https://", "mailto:")):
                webbrowser.open(target)
            elif os.path.exists(target):
                os.startfile(target)
            else:
                subprocess.Popen(target, shell=True)
            self.assistant_label.setText(f"Открыто: {target}")
        except (OSError, ValueError) as error:
            self.assistant_label.setText(f"Не удалось открыть {target}: {error}")


    def activate_assistant(self):

     self.jarvis_state = not self.jarvis_state

     if self.jarvis_state:
        self.jarvis_button.setText("STOP")
        self.jarvis_button.setProperty("active", True)
        self.jarvis_button.style().unpolish(self.jarvis_button)
        self.jarvis_button.style().polish(self.jarvis_button)

        self.assistant_label.setText("JARVIS слушает...")

        # запускаем пульс
        self.pulse_anim.start()

        print("Jarvis ON")

     else:
        self.jarvis_button.setText("START")
        self.jarvis_button.setProperty("active", False)
        self.jarvis_button.style().unpolish(self.jarvis_button)
        self.jarvis_button.style().polish(self.jarvis_button)

        self.assistant_label.setText("Нажмите кнопку чтобы активировать JARVIS")

        # выключаем пульс
        self.pulse_anim.stop()
        self.glow.setBlurRadius(40)

        print("Jarvis OFF")

    def _set_assistant_ui(self, enabled, message=None):
        self.jarvis_state = bool(enabled)
        if hasattr(self, "assistant_toggle"):
            assistant_was_checked = self.assistant_toggle.isChecked()
            self.assistant_toggle.blockSignals(True)
            self.assistant_toggle.setChecked(self.jarvis_state)
            self.assistant_toggle.blockSignals(False)
            # setChecked() with blocked signals does not emit stateChanged, so
            # the knob animation would stay in the opposite position while the
            # track already changed colour.  Re-run it only for a real change.
            if (
                assistant_was_checked != self.jarvis_state
                and hasattr(self.assistant_toggle, "start_animation")
            ):
                self.assistant_toggle.start_animation()
        if hasattr(self, "microphone_toggle"):
            microphone_was_checked = self.microphone_toggle.isChecked()
            self.microphone_toggle.blockSignals(True)
            self.microphone_toggle.setChecked(self._microphone_enabled)
            self.microphone_toggle.blockSignals(False)
            if (
                microphone_was_checked != bool(self._microphone_enabled)
                and hasattr(self.microphone_toggle, "start_animation")
            ):
                self.microphone_toggle.start_animation()
        self.jarvis_button.setText("STOP" if self.jarvis_state else "START")
        self.jarvis_button.setProperty("active", self.jarvis_state)
        self.jarvis_button.style().unpolish(self.jarvis_button)
        self.jarvis_button.style().polish(self.jarvis_button)
        if self.jarvis_state:
            self.pulse_anim.start()
            self.assistant_label.setText(message or "JARVIS слушает...")
        else:
            self.pulse_anim.stop()
            self.glow.setBlurRadius(40)
            self.assistant_label.setText(message or "Нажмите кнопку чтобы активировать JARVIS")

    def _assistant_toggle(self, checked):
        """Make the sidebar assistant switch control the real voice runtime."""
        desired = bool(checked)
        if desired == bool(self.jarvis_state):
            return
        if self._voice_toggle_pending:
            # A start/stop request is still in flight; keep the switch on the
            # state the backend last confirmed instead of queuing duplicates.
            self.assistant_toggle.setChecked(bool(self.jarvis_state))
            return
        self._toggle_voice_runtime()

    def handle_composer_tool(self, tool: str):
        """Composer «+» → tools: real help, Figma MCP status, plugin manager."""
        from features.integrations import show_composer_tool

        show_composer_tool(self, tool)

    def toggle_fullscreen_window(self):
        # Fullscreen/window mode belongs to the application shell, not the
        # compact HUD presentation.  A transition from widget mode must first
        # restore the shell so the user never gets a fullscreen transparent
        # widget with a hidden settings/navigation layer underneath.
        if getattr(self, "widget_mode", False):
            self.toggle_widget_mode()

        currently_fullscreen = self._fullscreen_mode or self.isMaximized() or self.isFullScreen()
        if currently_fullscreen:
            normal = QRect(getattr(self, "_normal_geometry", self._launch_geometry))
            self._fullscreen_geometry_mode = False
            self._fullscreen_mode = False
            self.showNormal()
            available = self._available_screen_geometry()
            width = min(normal.width(), available.width())
            height = min(normal.height(), available.height())
            x = max(available.left(), min(normal.left(), available.right() - width + 1))
            y = max(available.top(), min(normal.top(), available.bottom() - height + 1))
            self.setGeometry(QRect(x, y, width, height))
            self.voice_mode_overlay.set_fullscreen_centered(False)
            self.fullscreen_button.setToolTip("Развернуть на весь экран")
        else:
            # Preserve the user's current normal rectangle as the restore
            # target.  The expanded fullscreen rectangle must never replace
            # it.
            self._normal_geometry = QRect(self.geometry())
            self._fullscreen_geometry_mode = True
            self._fullscreen_mode = True
            # Use available monitor geometry so the taskbar and Start menu
            # remain outside the frameless Jarvis surface.
            self.showNormal()
            self.setGeometry(self._available_screen_geometry())
            self.voice_mode_overlay.set_fullscreen_centered(True)
            self.fullscreen_button.setToolTip("Вернуть размер окна")
        self._refresh_sidebar_layout()
        self.raise_hud_controls()

    def changeEvent(self, event):
        """Keep the fullscreen flag and control tooltip in sync with Qt."""
        super().changeEvent(event)
        if event.type() != QEvent.Type.WindowStateChange:
            return
        actual_native_fullscreen = self.isFullScreen() or self.isMaximized()
        if actual_native_fullscreen:
            self._fullscreen_mode = True
        elif not self._fullscreen_geometry_mode:
            self._fullscreen_mode = False
        button = getattr(self, "fullscreen_button", None)
        if button is not None:
            button.setToolTip(
                "Вернуть размер окна" if self._fullscreen_mode else "Развернуть на весь экран"
            )

    def _available_screen_geometry(self):
        screen = self.screen() or QApplication.primaryScreen()
        if screen is not None:
            full = screen.geometry()
            available = screen.availableGeometry()
            if available.bottom() >= full.bottom():
                reserve = max(24, round(48 * screen.logicalDotsPerInch() / 96.0))
                available.setBottom(max(available.top(), full.bottom() - reserve))
            return available
        return QRect(0, 0, 1280, 850)

    def capture_initial_window_geometry(self) -> None:
        """Capture the normal launch rectangle after the native show event."""
        if self._fullscreen_mode or self.isMaximized() or self.isFullScreen():
            return
        geometry = QRect(self.geometry())
        if geometry.width() > 0 and geometry.height() > 0:
            self._launch_geometry = geometry
            self._normal_geometry = QRect(geometry)

    def dialog_stylesheet(self):
        accent_hover = self.accent_color.lighter(120).name()
        if self.visual_settings["glass_enabled"]:
            popup_background = (
                "qlineargradient(x1:0,y1:0,x2:1,y2:1,"
                "stop:0 rgba(20,20,25,220),stop:0.35 rgba(15,15,20,220),"
                "stop:0.65 rgba(10,10,15,230),stop:1 rgba(30,30,35,220))"
            )
        else:
            popup_background = "rgba(15,15,20,220)"
        return f"""
            QDialog {{ background: {popup_background}; color: {self.text_color_hex};
                border: 1px solid rgba(255,255,255,55); border-radius: 15px; }}
            QMenu {{ background: {popup_background}; color: {self.text_color_hex};
                border: 1px solid rgba(255,255,255,55); border-radius: 15px; padding: 6px; }}
            QLabel, QGroupBox, QCheckBox, QRadioButton {{ color: {self.text_color_hex}; }}
            QGroupBox, QGroupBox#settingsTile {{ border: 1px solid rgba(255,255,255,55); border-radius: 12px;
                margin-top: 10px; padding: 14px 8px 8px; }}
            QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 5px;
                color: {self.accent_hex}; }}
            QFrame#settingsTile {{ background: rgba(255,255,255,18); border: 1px solid rgba(255,255,255,45);
                border-radius: 12px; }}
            QPushButton#settingsTileButton {{ background: {self.accent_hex}; color: #071116;
                border: none; border-radius: 9px; padding: 8px 12px; min-height: 20px; }}
            QPushButton, QDialogButtonBox QPushButton {{ background: {self.accent_hex};
                color: #071116; border: none; border-radius: 9px; padding: 8px 18px;
                min-height: 18px; }}
            QPushButton:hover, QDialogButtonBox QPushButton:hover {{ background: {accent_hover}; }}
            QComboBox, QLineEdit, QSpinBox {{ background: rgba(255,255,255,225); color: #111820;
                border: 1px solid rgba(255,255,255,100); border-radius: 7px; padding: 5px; }}
            QComboBox QAbstractItemView {{ background: #171b24; color: #ffffff;
                selection-background-color: {self.accent_hex}; selection-color: #071116; }}
            QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px;
                border: 1px solid rgba(255,255,255,100); background: rgba(255,255,255,25); }}
            QCheckBox::indicator:checked {{ background: {self.accent_hex}; border: 1px solid {self.accent_hex}; }}
        """

    def toggle_widget_mode(self):
        """Toggle a transparent HUD-only presentation while keeping voice ready."""
        _ui_trace(
            "widget_mode.toggle.begin",
            current=getattr(self, "widget_mode", False),
            window_geometry=self.geometry().getRect(),
        )
        self.widget_mode = not getattr(self, "widget_mode", False)
        self.main_container.setProperty("widgetMode", self.widget_mode)
        self.main_container.style().unpolish(self.main_container)
        self.main_container.style().polish(self.main_container)
        for widget in getattr(self, "widget_chrome_widgets", []):
            widget.setVisible(not self.widget_mode)
        # Keep native frameless controls hidden in widget mode even after a
        # restore/fullscreen transition recreates their visibility state.
        for widget in (
            getattr(self, "fullscreen_button", None),
            getattr(self, "_window_minimize_button", None),
            getattr(self, "_window_close_button", None),
        ):
            if widget is not None:
                widget.setVisible(not self.widget_mode)
        if self.widget_mode:
            self.setWindowOpacity(1.0)
            self.pages.setCurrentIndex(0)
        else:
            self.setWindowOpacity(self.visual_settings["window_opacity"] / 100.0)
        # The root window owns the complete theme.  Do not install a partial
        # stylesheet on main_container: that masks inherited rules and was the
        # source of white/unformatted descendants after mode switches.
        self.apply_styles()
        self.apply_hud_hitbox_offset()
        self.raise_hud_controls()
        self._refresh_sidebar_layout()
        _ui_trace(
            "widget_mode.toggle.end",
            current=self.widget_mode,
            window_geometry=self.geometry().getRect(),
            pinned_geometry=self.pinned_chats_list.geometry().getRect(),
            pinned_viewport=(
                self.pinned_chats_list.viewport().width(),
                self.pinned_chats_list.viewport().height(),
            ),
        )

    def _refresh_sidebar_layout(self):
        """Re-activate the sidebar after visibility changes before first input."""
        main_layout = self.layout()
        container_layout = getattr(self, "main_container", None)
        container_layout = container_layout.layout() if container_layout is not None else None
        if main_layout is not None:
            main_layout.activate()
        if container_layout is not None:
            container_layout.activate()
        sidebar_layout = getattr(self, "sidebar_layout", None)
        if sidebar_layout is not None:
            sidebar_layout.activate()
        for widget in (
            getattr(self, "pinned_chats_list", None),
            getattr(self, "chats_list", None),
        ):
            if widget is not None:
                widget.doItemsLayout()
                widget.updateGeometry()
                widget.viewport().update()
        _ui_trace(
            "sidebar.refresh",
            widget_mode=getattr(self, "widget_mode", None),
            window_geometry=self.geometry().getRect(),
            pinned_geometry=self.pinned_chats_list.geometry().getRect()
            if hasattr(self, "pinned_chats_list") else None,
            pinned_viewport=(self.pinned_chats_list.viewport().width(), self.pinned_chats_list.viewport().height())
            if hasattr(self, "pinned_chats_list") else None,
            pinned_count=self.pinned_chats_list.count() if hasattr(self, "pinned_chats_list") else None,
        )

    def showEvent(self, event):
        """Finalize sidebar geometry after the first native show/layout pass."""
        super().showEvent(event)
        _ui_trace("window.show", geometry=self.geometry().getRect(), widget_mode=getattr(self, "widget_mode", None))
        self._refresh_sidebar_layout()
        # Desk is the only startup/restore visual unless the functional GAME
        # mode is active.  Do not reset an already active Game Mode.
        if not getattr(self, "_game_mode_active", False):
            self._apply_visual_mode(False)

    def handle_tech_action(self, name):
        """Execute the portable equivalent of each original TECH-A action."""
        try:
            if name == "CFG":
                self.ensure_full_ui()
            bound_name = self.widget_settings.get("actions", {}).get(name, name)
            if bound_name == "CUSTOM":
                self.open_custom_target(self.widget_settings.get("targets", {}).get(name, ""), name)
                return
            if bound_name in TECH_ACTION_BUTTONS and bound_name != name:
                name = bound_name
            if name == "COMP":
                os.startfile("shell:MyComputerFolder")
                message = "Открыт Этот компьютер"
            elif name == "DOCS":
                os.startfile(os.path.join(os.path.expanduser("~"), "Documents"))
                message = "Открыты Документы"
            elif name == "CTRL":
                os.startfile("ms-settings:")
                message = "Открыты Параметры Windows"
            elif name == "DESK":
                self.show_desktop()
                message = "Показан рабочий стол"
            elif name == "XPLR":
                enabled = self.hud.animation.toggle_big_animation()
                message = f"ANI {'ON' if enabled else 'OFF'}"
            elif name == "CHRM":
                browser = self.open_chrome()
                message = f"Открыт {browser}"
            elif name == "GAME":
                message = self.toggle_game_mode()
            elif name == "CFG":
                self.menu.setCurrentRow(3)
                message = "Открыты настройки Jarvis"
            else:
                message = f"TECH-A: {name}"
            self.assistant_label.setText(message)
            print(f"TECH-A action: {name} -> {message}")
        except OSError as error:
            message = f"Не удалось выполнить {name}: {error}"
            self.assistant_label.setText(message)
            print(message)

    @staticmethod
    def open_chrome():
        chrome_candidates = [
            os.path.join(os.environ.get("ProgramFiles", ""), "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(os.environ.get("ProgramFiles(x86)", ""), "Google", "Chrome", "Application", "chrome.exe"),
        ]
        for chrome_path in chrome_candidates:
            if chrome_path and os.path.isfile(chrome_path):
                subprocess.Popen([chrome_path, "--new-window"])
                return "Chrome"
        webbrowser.open("about:blank")
        return "браузер по умолчанию"

    @staticmethod
    def show_desktop():
        try:
            import win32com.client
            win32com.client.Dispatch("Shell.Application").ToggleDesktop()
        except Exception:
            # Fallback for systems without the pywin32 COM wrapper.
            user32 = ctypes.windll.user32
            user32.keybd_event(0x5B, 0, 0, 0)
            user32.keybd_event(0x44, 0, 0, 0)
            user32.keybd_event(0x44, 0, 2, 0)
            user32.keybd_event(0x5B, 0, 2, 0)

    def register_tech_fonts(self):
        families = {}
        font_dir = os.path.join(BASE_DIR, "assets", "fonts")

        for label, filename in TECH_FONT_FILES.items():
            path = os.path.join(font_dir, filename)
            font_id = QFontDatabase.addApplicationFont(path)
            loaded = QFontDatabase.applicationFontFamilies(font_id)
            if loaded:
                families[label] = loaded[0]

        return families

    def apply_font_family(self, label):
        family = self.tech_font_families.get(label)
        if not family:
            return

        self._set_interface_font_family(family)

    def _set_interface_font_family(self, family):
        family = str(family or "").strip()
        if not family:
            return

        self.active_font_family = family
        self.ui_settings.setValue("font_family", family)
        self.apply_application_font()
        if hasattr(self, "hud"):
            self.hud.set_interface_font(family)
        if hasattr(self, "chat_view"):
            self.chat_view.page().runJavaScript(
                "window.applyThemeSettings && window.applyThemeSettings(" +
                # The conversation uses its own readable Codex-like stack;
                # changing the HUD font must not make chat text decorative.
                json.dumps({"font_family": "Inter, Segoe UI, Arial, sans-serif"}, ensure_ascii=False) + ");"
            )
        self._refresh_font_choice_state()

    def _refresh_font_choice_state(self):
        """Keep the visible font chips synchronized with the real active family."""
        for button, family in getattr(self, "_font_choice_buttons", []):
            active = str(family).casefold() == str(self.active_font_family).casefold()
            border = self.accent_hex if active else "transparent"
            background = f"rgba({self.accent_color.red()},{self.accent_color.green()},{self.accent_color.blue()},45)" if active else "transparent"
            button.setStyleSheet(
                f"QPushButton {{ color:{self.accent_hex if active else '#8da1a8'}; "
                f"font-weight:{'700' if active else '400'}; border:1px solid {border}; "
                f"border-radius:6px; padding:2px 7px; background:{background}; }}"
                f"QPushButton:hover {{ color:#eef5f7; border-color:{self.accent_hex}; }}"
            )

    def load_interface_font(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Загрузить шрифт",
            "",
            "Шрифты (*.ttf *.otf *.woff *.woff2)"
        )
        if not path:
            return
        font_id = QFontDatabase.addApplicationFont(path)
        families = QFontDatabase.applicationFontFamilies(font_id)
        if not families:
            return
        family = families[0]
        self.tech_font_families["Custom"] = family
        self._set_interface_font_family(family)

    def apply_application_font(self):
        """Force the selected family onto existing and future Qt widgets."""
        font = QFont(self.active_font_family, 10)
        QApplication.instance().setFont(font)
        for widget in self.findChildren(QWidget):
            widget_font = widget.font()
            widget_font.setFamily(self.active_font_family)
            widget.setFont(widget_font)
        if hasattr(self, "status_widget"):
            self.status_widget.refresh_style()

    def status_widget_stylesheet(self):
        """Floating status window in the shared desktop-widget card style."""
        from features import desktop_card_style as card_style

        frame = card_style.card_frame_stylesheet("QLabel", self.accent_hex)
        return frame[:-1] + (
            f" color: {card_style.TEXT}; padding: 6px; font-family: {card_style.FONT}; font-size: 12px; }}"
        )

    def apply_visual_settings(self):
        """Apply the existing main-window glass parameters to every popup."""
        if hasattr(self, "transparent_background_check"):
            self.visual_settings["transparent_background"] = self.transparent_background_check.isChecked()
            self.visual_settings["glass_enabled"] = self.glass_enabled_check.isChecked()
            self.visual_settings["window_opacity"] = self.window_opacity_spin.value()
            if hasattr(self, "glass_hint"):
                self.glass_hint.setText("Включено" if self.visual_settings["glass_enabled"] else "Выключено")
        for key, value in self.visual_settings.items():
            self.ui_settings.setValue(key, value)
        self.setAttribute(Qt.WA_TranslucentBackground, self.visual_settings["transparent_background"])
        self.setWindowOpacity(self.visual_settings["window_opacity"] / 100.0)
        if hasattr(self, "status_widget"):
            self.status_widget.refresh_style()
        if hasattr(self, "detached_weather"):
            self.detached_weather.card.setStyleSheet(self.detached_weather._card_stylesheet())
        if hasattr(self, "main_container"):
            self.apply_styles()
        if hasattr(self, "status_widget"):
            self.status_widget.refresh_style()
        for widget in QApplication.topLevelWidgets():
            if isinstance(widget, QDialog):
                widget.setAttribute(Qt.WA_TranslucentBackground, self.visual_settings["transparent_background"])
                widget.setWindowOpacity(self.visual_settings["window_opacity"] / 100.0)
                widget.setStyleSheet(self.dialog_stylesheet())

    def _set_window_opacity_from_slider(self, value):
        value = max(20, min(100, int(value)))
        self.window_opacity_spin.blockSignals(True)
        self.window_opacity_spin.setValue(value)
        self.window_opacity_spin.blockSignals(False)
        self.visual_settings["window_opacity"] = value
        self.ui_settings.setValue("window_opacity", value)
        self.ui_settings.sync()
        self.setWindowOpacity(value / 100.0)

    def apply_datetime_settings(self):
        """Persist and apply the general clock/date presentation settings."""
        self.datetime_settings = {
            "time_format": self.time_format_combo.currentData(),
            "date_format": self.date_format_combo.currentData(),
            "time_size": self.time_size_spin.value(),
            "date_size": self.date_size_spin.value(),
        }
        for key, value in self.datetime_settings.items():
            self.ui_settings.setValue(key, value)
        if hasattr(self, "hud"):
            self.hud.set_datetime_settings(self.datetime_settings)

    def set_startup_diagnostic_enabled(self, enabled):
        self.ui_settings.setValue("startup_diagnostic_enabled", bool(enabled))

    def set_startup_widget_mode(self, enabled):
        self.startup_widget_mode = bool(enabled)
        self.ui_settings.setValue("startup_widget_mode", self.startup_widget_mode)

    def set_windows_autostart(self, enabled):
        """Manage the optional HKCU startup entry without administrator rights."""
        try:
            actual = set_windows_autostart(bool(enabled))
            if hasattr(self, "windows_autostart_check"):
                self.windows_autostart_check.blockSignals(True)
                self.windows_autostart_check.setChecked(actual)
                self.windows_autostart_check.blockSignals(False)
            self.assistant_label.setText(
                "Автозапуск Windows включён" if actual else "Автозапуск Windows выключен"
            )
        except (OSError, ImportError) as error:
            if hasattr(self, "windows_autostart_check"):
                self.windows_autostart_check.blockSignals(True)
                self.windows_autostart_check.setChecked(False)
                self.windows_autostart_check.blockSignals(False)
            self.assistant_label.setText(f"Автозапуск недоступен: {error}")

    @staticmethod
    def enumerate_audio_sources():
        sources = [("Системный выбор", -1)]
        try:
            import sounddevice as sd
            for index, device in enumerate(sd.query_devices()):
                if device.get("max_input_channels", 0) > 0:
                    sources.append((f"{index}: {device['name']}", index))
        except Exception as error:
            print(f"Audio device enumeration failed: {error}")
        return sources

    @staticmethod
    def enumerate_video_sources(preferred_index=0):
        """Return the configured camera without probing hardware at startup.

        Opening several DirectShow indices synchronously while constructing
        the settings page delayed the first HUD and produced repeated
        ``VideoCapture`` backend errors on machines without those devices.
        Actual availability is checked by the on-demand device capability and
        snapshot endpoints; the selected index remains editable here.
        """
        try:
            index = int(preferred_index)
        except (TypeError, ValueError):
            index = 0
        if index < 0:
            index = 0
        return [(f"Камера {index} (проверка по запросу)", index)]

    def apply_hardware_settings(self):
        if not hasattr(self, "audio_source_combo") or not hasattr(self, "video_source_combo"):
            return
        self.hardware_settings = {
            "audio_input_device": self.audio_source_combo.currentData(),
            "video_input_device": self.video_source_combo.currentData(),
        }
        for key, value in self.hardware_settings.items():
            self.ui_settings.setValue(key, value)

        def failed(_error):
            _ui_trace("hardware.settings.sync_failed")

        self._run_network_operation(
            "hardware-settings",
            lambda _data: None,
            failed,
            payload=self.hardware_settings,
        )

    def pick_color(self, initial, title):
        dialog = QColorDialog(initial, self)
        dialog.setWindowFlag(Qt.WindowType.Dialog, True)
        dialog.setWindowTitle(title)
        dialog.setOption(QColorDialog.DontUseNativeDialog, True)
        # A translucent child dialog lets mouse events fall through to the
        # main window on Windows.  That was opening the assistant widget when
        # the user clicked OK.  Keep the dialog opaque and application-modal.
        dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
        dialog.setModal(True)
        dialog.setStyleSheet("""
            QColorDialog, QDialog { background:#171922; color:#F4F7FA; }
            QColorDialog QLabel, QDialog QLabel { color:#F4F7FA; }
            QColorDialog QSpinBox, QColorDialog QLineEdit {
                background:#252A36; color:#F4F7FA; border:1px solid #4A5263;
                border-radius:5px; padding:3px;
            }
            QColorDialog QPushButton {
                background:#27303D; color:#F4F7FA; border:1px solid #566176;
                border-radius:6px; padding:6px 14px;
            }
            QColorDialog QPushButton:hover { background:#3A4658; }
        """)
        result = dialog.exec()
        return dialog.selectedColor() if result == QDialog.DialogCode.Accepted else QColor()

    def choose_accent_color(self):
        color = self.pick_color(self.accent_color, "Выберите акцентный цвет")
        if not color.isValid():
            return

        self._set_accent_palette(color.name())

    def pick_glass_tint(self):
        current = QColor(self.visual_settings.get("glass_tint", "#000000"))
        color = self.pick_color(current, "Выберите оттенок стекла")
        if color.isValid():
            self._set_glass_tint(color.name())

    def _set_accent_palette(self, value):
        color = QColor(str(value))
        if not color.isValid():
            return

        self.accent_color = color
        self.accent_hex = color.name()
        self.ui_settings.setValue("accent_color", self.accent_hex)
        self.hud.set_accent_color(color)
        self.jarvis_button.set_accent_color(color)
        if getattr(self, "desktop_widgets", None) is not None:
            self.desktop_widgets.refresh_styles()
        if hasattr(self, "composer") and hasattr(self.composer, "set_accent_color"):
            self.composer.set_accent_color(self.accent_hex)
        self._refresh_start_button_style()
        for toggle in getattr(self, "sidebar_toggles", []):
            toggle.set_accent_color(color)
        # ProviderSwitch paints its own Figma control and therefore does not
        # inherit the stylesheet accent replacement used by the rest of the
        # settings page.  Refresh every live switch explicitly.
        for provider_switch in self.findChildren(ProviderSwitch):
            provider_switch.accent_color = QColor(color)
            provider_switch.update()
        self.accent_value_label.setText(
            f"{self.accent_hex.upper()}  RGB {color.red()}, {color.green()}, {color.blue()}"
        )
        self.apply_styles()
        self._refresh_font_choice_state()
        if hasattr(self, "general_page"):
            self.general_page.style().unpolish(self.general_page)
            self.general_page.style().polish(self.general_page)
            self.general_page.update()
        self._refresh_chat_identity()
        self._refresh_active_chat_visuals()

    def _set_glass_tint(self, value):
        """Change the Glass surface tint without changing the UI accent."""
        color = QColor(str(value))
        if not color.isValid():
            return
        self.visual_settings["glass_tint"] = color.name().upper()
        self.ui_settings.setValue("glass_tint", self.visual_settings["glass_tint"])
        self.apply_styles()
        if hasattr(self, "status_widget"):
            self.status_widget.refresh_style()
        for widget in QApplication.topLevelWidgets():
            if isinstance(widget, QDialog):
                widget.setStyleSheet(self.dialog_stylesheet())

    def _refresh_start_button_style(self):
        """Rebuild the START sphere palette from the current accent color."""
        if not hasattr(self, "jarvis_button"):
            return
        accent = QColor(self.accent_color)
        light = accent.lighter(155).name()
        mid = accent.lighter(115).name()
        dark = accent.darker(220).name()
        deep = accent.darker(360).name()
        hover_light = accent.lighter(175).name()
        hover_mid = accent.lighter(130).name()
        self.jarvis_button.setStyleSheet(f"""
            QPushButton#jarvisStart {{
                color: {self.text_color_hex}; border-radius: 75px;
                border: 1px solid {accent.name()};
                background: qradialgradient(cx:0.5, cy:0.42, radius:0.62,
                    stop:0 {light}, stop:0.34 {mid}, stop:0.72 {dark}, stop:1 {deep});
            }}
            QPushButton#jarvisStart:hover {{
                border: 2px solid {hover_light};
                background: qradialgradient(cx:0.5, cy:0.42, radius:0.62,
                    stop:0 {hover_light}, stop:0.34 {hover_mid}, stop:1 {deep});
            }}
        """)
        self.jarvis_button.style().unpolish(self.jarvis_button)
        self.jarvis_button.style().polish(self.jarvis_button)
        self.jarvis_button.update()
        if hasattr(self, "glow"):
            self.glow.setColor(accent)

    def choose_text_color(self):
        color = self.pick_color(self.text_color, "Выберите цвет текста")
        if not color.isValid():
            return

        self.text_color = color
        self.text_color_hex = color.name()
        self.ui_settings.setValue("font_color", self.text_color_hex)
        self.hud.set_text_color(color)
        self.jarvis_button.set_text_color(color)
        self.font_color_value_label.setText(
            f"{self.text_color_hex.upper()}  RGB {color.red()}, {color.green()}, {color.blue()}"
        )
        self.apply_styles()


    # ---------------- HOVER MENU BUTTON ----------------

    def eventFilter(self, obj, event):
        from features.window.controller import handle_event_filter

        return handle_event_filter(self, obj, event)

    def save_panel_position(self, button):
        for name, candidate in self.hud_panel_button_map.items():
            if candidate is button:
                anchor_offset_x = int(button.property("panelAnchorOffsetX") or 0)
                anchor_offset_y = int(button.property("panelAnchorOffsetY") or 0)
                anchor_x = int(button.x()) + anchor_offset_x
                anchor_y = int(button.y()) + anchor_offset_y
                button.setProperty("panelAnchorX", anchor_x)
                button.setProperty("panelAnchorY", anchor_y)
                # apply_hud_hitbox_offset() reapplies the stored base geometry
                # after mode switches; keep that base in sync with calibration.
                button.setProperty("hitboxBaseX", int(button.x()))
                button.setProperty("hitboxBaseY", int(button.y()))
                saved_position = {
                    "x": anchor_x,
                    "y": anchor_y,
                    "angle": round(getattr(button, "panel_angle", 0), 1),
                }
                if isinstance(button, RotatablePanelButton):
                    saved_position["font_size"] = int(button.panel_font_size)
                profiles = self.widget_settings.setdefault("panel_positions_by_mode", {})
                profiles.setdefault(self.panel_calibration_profile, {})[name] = saved_position
                # Keep the legacy key synchronized only for the accepted
                # widget profile. Fullscreen calibration remains independent.
                if self.panel_calibration_profile == "widget":
                    self.widget_settings.setdefault("panel_positions", {})[name] = saved_position
                self.ui_settings.setValue(
                    "widget_settings",
                    json.dumps(self.widget_settings, ensure_ascii=False),
                )
                print(f"Panel anchor saved: {name} -> ({anchor_x}, {anchor_y})")
                return


    # ---------------- CHAT MENU ----------------

    def _run_network_operation(
        self, operation, callback, error_callback, *, params=None, payload=None,
        failure_callback=None, on_complete=None,
    ):
        """Run a bounded network operation and deliver its result on the GUI thread."""

        def completion(token):
            self._network_operation_finished(token)
            if on_complete is not None:
                on_complete()

        return start_network_operation(
            self,
            operation,
            callback,
            error_callback,
            self._network_jobs,
            payload=payload,
            params=params,
            completion_callback=completion,
            failure_callback=failure_callback,
        )

    def _run_session_operation(
        self, operation, chat_id, *, on_success=None, on_failure=None, params=None, payload=None,
    ):
        """Run one chat-session mutation, rejecting duplicate clicks.

        The operation key covers the session and action, so a second click can
        not issue a duplicate destructive request while the first is in flight.
        """

        key = (operation, str(chat_id))
        if key in self._session_ops_pending:
            return False
        self._session_ops_pending.add(key)

        def success(data):
            if on_success is not None:
                on_success(data)

        def failure(api_failure):
            _ui_trace(
                "session.operation.failed",
                operation=operation,
                kind=str(getattr(api_failure, "kind", "")),
                status=getattr(api_failure, "status", None),
            )
            if on_failure is not None:
                on_failure(api_failure)
            else:
                self._notify_operation_failure(operation, api_failure)

        self._run_network_operation(
            operation,
            success,
            lambda _error: None,
            params={"chat_id": str(chat_id), **(params or {})},
            payload=payload,
            failure_callback=failure,
            on_complete=lambda: self._session_ops_pending.discard(key),
        )
        return True

    def _remove_chat_item(self, chat_id):
        """Remove a chat card from both lists by id, tolerating a refreshed list."""

        target = str(chat_id)
        for list_widget in (
            getattr(self, "pinned_chats_list", None),
            getattr(self, "chats_list", None),
        ):
            if list_widget is None:
                continue
            for row in range(list_widget.count() - 1, -1, -1):
                item = list_widget.item(row)
                if str(item.data(Qt.ItemDataRole.UserRole) or "") == target:
                    list_widget.takeItem(row)

    def _prune_network_jobs(self):
        """Keep jobs until their GUI-thread completion callback releases them.

        A Python request can finish before its queued result callback is
        delivered. Pruning on thread liveness would drop that callback's Qt
        objects while the event is still pending.
        """
        return

    def _network_operation_finished(self, job_token=None):
        # Remove only the job whose QThread emitted finished. Scanning every
        # active QThread with isRunning() from a queued finish callback raced
        # with concurrent SSL/COM work and produced a native access violation.
        if job_token is None:
            JarvisUI._prune_network_jobs(self)
        else:
            self._network_jobs = [
                job for job in self._network_jobs
                if len(job) < 4 or job[3] is not job_token
            ]
        _ui_trace("network_job.finished", active_jobs=len(self._network_jobs))
        if self._closing_after_jobs and not self._network_jobs:
            QTimer.singleShot(0, self.close)

    def load_chat_model(self):
        """Refresh the chat model through the existing background settings worker."""
        if self._closing_after_jobs:
            return
        self._chat_model_generation += 1
        generation = self._chat_model_generation
        self.chat_model_combo.setEnabled(False)
        self.chat_subtitle.setText("Загрузка провайдера и модели…")
        self._run_network_operation(
            "load",
            lambda data: self._apply_chat_model_settings(generation, data),
            lambda error: self._chat_model_failed(generation, error),
        )

    def _sync_chat_model_from_settings(self, settings):
        """Keep the chat header model in sync with the active provider.

        Called with an already fetched /settings/llm bundle, so switching the
        provider (or saving its dialog) cannot leave the previous provider's
        model in the chat selector — selecting a model there later would
        otherwise save the old provider back.
        """

        if not isinstance(settings, dict) or not settings.get("provider"):
            return
        provider = str(settings["provider"]).lower()
        model = str((settings.get("llm_connection") or {}).get("model") or "").strip()
        if (
            provider == getattr(self, "_chat_provider", None)
            and model == getattr(self, "_chat_model_confirmed", None)
        ):
            return
        self._chat_model_generation += 1
        self._apply_chat_model_settings(self._chat_model_generation, settings)

    def _apply_chat_model_settings(self, generation, settings):
        if generation != self._chat_model_generation:
            return
        if not isinstance(settings, dict) or not settings.get("provider"):
            self._chat_model_failed(generation, "некорректный ответ backend")
            return
        provider = str(settings["provider"]).lower()
        connection = settings.get("llm_connection") or {}
        model = str(connection.get("model") or "").strip()
        config = settings.get("config") or {}
        if not model:
            self._chat_model_failed(generation, "активная модель не выбрана")
            return
        base_url_key = {
            "ollama": "HEL_OLLAMA_BASE_URL",
            "deepseek": "HEL_DEEPSEEK_BASE_URL",
            "freellmapi": "HEL_FREELLMAPI_BASE_URL",
        }.get(provider, "")
        base_url = str(config.get(base_url_key) or "")
        self._set_chat_model(provider, model, base_url, [model], config)
        if provider in {"ollama", "deepseek", "freellmapi"}:
            self._run_network_operation(
                "models",
                lambda data: self._apply_chat_model_catalog(generation, data),
                lambda error: self._chat_model_catalog_failed(generation, error),
                params={"provider": provider, "base_url": base_url},
            )

    def _apply_chat_model_catalog(self, generation, data):
        if generation != self._chat_model_generation:
            return
        models = [str(value) for value in data.get("models", []) if value] if isinstance(data, dict) else []
        current = self.chat_model_combo.currentText()
        if current not in models:
            models.insert(0, current)
        self.chat_model_combo.blockSignals(True)
        self.chat_model_combo.clear()
        self.chat_model_combo.addItems(models)
        self.chat_model_combo.setCurrentText(current)
        self.chat_model_combo.blockSignals(False)

    def _chat_model_catalog_failed(self, generation, error):
        if generation == self._chat_model_generation:
            self.chat_subtitle.setText(self.chat_subtitle.text() + f"  |  каталог недоступен: {error}")

    def _chat_model_failed(self, generation, error):
        if generation == self._chat_model_generation:
            self.chat_model_combo.setEnabled(False)
            self.chat_subtitle.setText(f"Не удалось загрузить активную модель: {error}")

    def _set_chat_model(self, provider, model, base_url, models, config):
        self._chat_provider = provider
        self._chat_model_confirmed = model
        self._chat_active_base_url = str(base_url or "")
        self._chat_provider_base_url = str(config.get("HEL_FREELLMAPI_BASE_URL") or base_url)
        self._chat_ollama_base_url = base_url
        self.chat_model_combo.blockSignals(True)
        self.chat_model_combo.clear()
        self.chat_model_combo.addItems(models or [model])
        self.chat_model_combo.setCurrentText(model)
        self.chat_model_combo.blockSignals(False)
        self.chat_model_combo.setEnabled(True)
        self.chat_subtitle.setText(f"Провайдер: {provider.title()}  |  Модель: {model}")
        self._set_chat_status_dot("#00aaff", "Модель готова к работе")

    def on_chat_model_changed(self, model):
        model = str(model or "").strip()
        if not model or not hasattr(self, "_chat_provider"):
            return
        if model == getattr(self, "_chat_model_confirmed", None):
            return
        provider = str(getattr(self, "_chat_provider", ""))
        prefix = {
            "ollama": "ollama",
            "deepseek": "deepseek",
            "freellmapi": "freellmapi",
        }.get(provider)
        if not prefix:
            return
        base_url = str(getattr(self, "_chat_active_base_url", "") or "")
        if provider == "freellmapi":
            base_url = str(
                getattr(self, "_chat_provider_base_url", base_url) or base_url
            )
        payload = {
            "provider": provider,
            f"{prefix}_base_url": base_url,
            f"{prefix}_model": model,
            # Saving a model must not leave a stale provider in the enabled
            # list: the backend keeps exactly one active provider.
            "enabled_providers": [provider],
        }
        self._chat_model_generation += 1
        generation = self._chat_model_generation
        self.chat_model_combo.setEnabled(False)
        self.chat_subtitle.setText(f"Сохраняю модель {model}…")
        def save_failed(error):
            if generation != self._chat_model_generation:
                return
            confirmed = self._chat_model_confirmed
            self.chat_model_combo.blockSignals(True)
            self.chat_model_combo.setCurrentText(confirmed)
            self.chat_model_combo.blockSignals(False)
            self.chat_model_combo.setEnabled(True)
            self.chat_subtitle.setText(f"Модель не сохранена: {error}. Активна {confirmed}.")
        self._run_network_operation(
            "save",
            lambda data: self._apply_chat_model_settings(generation, data),
            save_failed,
            payload=payload,
        )

    # ---------------- UI ----------------

    def build_ui(self):
        from pages.shell import build_main_ui

        build_main_ui(self)

    # ---------------- GAME MODE ----------------

    GAME_PRESETS = (
        "Counter-Strike 2",
        "Dota 2",
        "Valorant",
        "Minecraft",
        "Elden Ring",
        "The Witcher 3",
        "Cyberpunk 2077",
    )


    # ---------------- USER PROFILE ----------------

    def _refresh_user_profile_card(self, profile=None):
        profile = profile or {
            "display_name": self.ui_settings.value("profile_display_name", ""),
            "username": self.ui_settings.value("profile_username", ""),
            "avatar_path": self.ui_settings.value("profile_avatar_path", ""),
        }
        name = str(profile.get("display_name") or "Пользователь")
        username = str(profile.get("username") or "jarvis")
        self.profile_name_label.setText(name)
        self.profile_username_label.setText(f"@{username}")
        avatar_path = Path(str(profile.get("avatar_path") or ""))
        if avatar_path.is_file():
            pixmap = QPixmap(str(avatar_path)).scaled(
                42, 42, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            self.profile_avatar.setPixmap(pixmap)
            self.profile_avatar.setText("")
        else:
            self.profile_avatar.clear()
            self.profile_avatar.setText(name[:1].upper())
        self._refresh_chat_identity()
        self._refresh_active_chat_visuals()

    def _profile_avatar_url(self):
        path = Path(str(self.ui_settings.value("profile_avatar_path", "") or ""))
        if not path.is_file():
            return ""
        return QUrl.fromLocalFile(str(path.resolve())).toString()

    def _refresh_chat_identity(self):
        if not hasattr(self, "chat_avatar"):
            return
        self.chat_avatar.setStyleSheet(
            f"background:{self.accent_hex}; color:#071018; border-radius:20px; "
            "font-size:18px; font-weight:bold;"
        )
        if hasattr(self, "chat_view"):
            self.chat_view.page().runJavaScript(
                "window.applyThemeSettings && window.applyThemeSettings(" +
                json.dumps({
                    "accent_color": self.accent_hex,
                    "user_avatar_path": self._profile_avatar_url(),
                }, ensure_ascii=False) + ");"
            )

    def show_user_profile(self):
        self._sync_authenticated_email_to_profile()
        dialog = UserProfileDialog(self.ui_settings, self.accent_hex, self, self.dialog_stylesheet())
        dialog.saved.connect(self._refresh_user_profile_card)
        dialog.exec()

    def _account_section_extra(self, layout, edits, actions):
        # Fill empty profile fields (e-mail, name) from the account used to
        # sign in, then show them in the already-built inputs.
        from features import edition
        from features.activation import sync_profile_from_account

        if sync_profile_from_account(self.ui_settings, edition.fetch_state(timeout=2.0)):
            for key, widget in (edits or {}).items():
                if hasattr(widget, "setText") and not widget.text():
                    widget.setText(str(self.ui_settings.value(key, "") or ""))
            self._refresh_user_profile_card()

        avatar_row = QHBoxLayout()
        self._account_avatar_preview = QLabel()
        self._account_avatar_preview.setFixedSize(56, 56)
        self._account_avatar_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._account_avatar_preview.setStyleSheet(
            "border-radius: 28px; background: #3b4652; color: white; font-size: 22px; font-weight: bold;"
        )
        self._account_avatar_preview.setMask(QRegion(0, 0, 56, 56, QRegion.RegionType.Ellipse))
        change_avatar = QPushButton("СМЕНИТЬ АВАТАР")
        change_avatar.setObjectName("settingsTileButton")
        change_avatar.clicked.connect(self._choose_profile_avatar)
        avatar_row.addWidget(self._account_avatar_preview)
        avatar_row.addWidget(change_avatar)
        avatar_row.addStretch(1)
        layout.addLayout(avatar_row)
        self._refresh_account_avatar_preview()

        button = QPushButton("АККАУНТ И ЛИЦЕНЗИЯ")
        button.setObjectName("settingsTileButton")
        button.clicked.connect(self.show_account_center)
        actions.addWidget(button)

    def _refresh_account_avatar_preview(self):
        preview = getattr(self, "_account_avatar_preview", None)
        if preview is None:
            return
        path = Path(str(self.ui_settings.value("profile_avatar_path", "") or ""))
        if path.is_file():
            preview.setPixmap(QPixmap(str(path)).scaled(
                56, 56, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation,
            ))
        else:
            preview.clear()
            name = str(self.ui_settings.value("profile_display_name", "") or "")
            preview.setText((name[:1] or "J").upper())

    def _choose_profile_avatar(self):
        """Pick, crop and store a new avatar straight from Settings → Account."""
        import time as _time

        from profile_dialog import AvatarCropDialog

        selected, _ = QFileDialog.getOpenFileName(
            self, "Выбрать аватар", "", "Изображения (*.png *.jpg *.jpeg *.webp *.bmp)"
        )
        if not selected:
            return
        image = QImage(selected)
        if image.isNull():
            QMessageBox.warning(self, "Аватар", "Не удалось открыть изображение.")
            return
        crop = AvatarCropDialog(image, self)
        if crop.exec() != QDialog.DialogCode.Accepted:
            return
        target_dir = Path(BASE_DIR) / "assets" / "profile"
        target_dir.mkdir(parents=True, exist_ok=True)
        target = target_dir / f"avatar_{_time.time_ns()}.png"
        if not crop.preview.cropped_image().save(str(target), "PNG"):
            QMessageBox.warning(self, "Аватар", "Не удалось сохранить аватар.")
            return
        self.ui_settings.setValue("profile_avatar_path", str(target))
        self.ui_settings.sync()
        self._refresh_account_avatar_preview()
        self._refresh_user_profile_card()

    def show_account_center(self):
        # One account: the jarvis-assist.pro cabinet session used for
        # activation (Google / Telegram / e-mail) plus this PC's license.
        from features import edition
        from features.activation import CabinetAccountDialog

        if edition.fetch_state():
            CabinetAccountDialog(self).exec()
            return
        coordinator = self._account_coordinator
        if coordinator is None:
            self.assistant_label.setText("Account Layer недоступен; Local Mode продолжает работать")
            return
        dialog = AccountCenterDialog(coordinator, self)
        dialog.exec()

    def _sync_authenticated_email_to_profile(self):
        """Expose the verified Account identity in both local profile views."""
        coordinator = getattr(self, "_account_coordinator", None)
        if coordinator is None:
            return
        try:
            email = str(coordinator.context().account.email or "").strip()
        except (AttributeError, OSError, ValueError, TypeError):
            return
        if email and not str(self.ui_settings.value("profile_email", "")).strip():
            self.ui_settings.setValue("profile_email", email)
            self.ui_settings.sync()

    # ---------------- WEATHER ----------------

    @staticmethod
    def _read_local_env_value(name):
        """Read one local development value without exposing the env file."""
        candidates = (
            Path(BASE_DIR).parent / "backend" / "dev.env",
            Path(BASE_DIR).parent / "backend" / ".env",
        )
        prefix = f"{name}="
        for env_path in candidates:
            try:
                if not env_path.is_file():
                    continue
                for raw_line in env_path.read_text(encoding="utf-8").splitlines():
                    line = raw_line.strip()
                    if not line or line.startswith("#") or not line.startswith(prefix):
                        continue
                    value = line[len(prefix):].strip()
                    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                        value = value[1:-1]
                    return value.strip() or None
            except (OSError, UnicodeError):
                continue
        return None

    # ---------------- STYLES ----------------

    def apply_styles(self):
        from app.theme import apply_theme

        apply_theme(self)

    # ---------------- COMMAND ----------------

    # ---------------- DRAG WINDOW ----------------

    def contextMenuEvent(self, event):
        """Quick actions for the transparent main HUD surface."""
        menu = QMenu(self)
        menu.setStyleSheet(self.dialog_stylesheet())
        new_chat = menu.addAction("Новый чат")
        agents = menu.addAction("Агенты")
        providers = menu.addAction("Провайдеры")
        menu.addSeparator()
        exit_action = menu.addAction("Выход")
        selected = menu.exec(event.globalPos())
        if selected is new_chat:
            self.ensure_full_ui()
            self.menu.setCurrentRow(1)
            self.pages.setCurrentIndex(1)
        elif selected is agents:
            self.show_panel_dialog("ДОСТУПНЫЕ АГЕНТЫ", [
                "Main Agent", "Planner", "Executor", "Critic", "File",
                "Network", "Web", "Vision", "Memory", "Performance",
            ])
        elif selected is providers:
            self.show_panel_dialog("ПРОВАЙДЕРЫ", [
                "Ollama", "Codex", "Claude", "FreeLLMAPI",
            ])
        elif selected is exit_action:
            self.close()
        event.accept()

    def resizeEvent(self, event):
        """Keep the TECH-A HUD at its canonical size when the window grows."""
        super().resizeEvent(event)
        _ui_trace(
            "window.resize",
            geometry=self.geometry().getRect(),
            widget_mode=getattr(self, "widget_mode", None),
            pinned_geometry=self.pinned_chats_list.geometry().getRect()
            if hasattr(self, "pinned_chats_list") else None,
            sidebar_min_height=self.sidebar_layout.minimumSize().height()
            if hasattr(self, "sidebar_layout") else None,
            root_min_height=self.layout().minimumSize().height()
            if self.layout() is not None else None,
        )
        container = getattr(self, "hud_container", None)
        if container is None:
            return
        size = JarvisHUD.HUD_SIZE
        if container.size() != QSize(size, size):
            container.setFixedSize(size, size)
        hud = getattr(self, "hud", None)
        if hud is not None and hud.size() != QSize(size, size):
            hud.setFixedSize(size, size)
        self.raise_hud_controls()

    def closeEvent(self, event):
        """Hide to the tray unless an explicit exit was requested."""
        tray = getattr(self, "_tray_manager", None)
        if not getattr(self, "_force_exit", False) and tray is not None and tray.available:
            _ui_trace("window.close.hidden_to_tray")
            event.ignore()
            self.hide()
            return
        self._shutdown_application(event)





    def mousePressEvent(self, event):
        self.oldPos = event.globalPosition().toPoint()

    def mouseMoveEvent(self, event):
        current_pos = event.globalPosition().toPoint()
        if self.oldPos is None:
            self.oldPos = current_pos
            return
        delta = QPoint(current_pos - self.oldPos)
        self.move(self.x() + delta.x(), self.y() + delta.y())
        self.oldPos = current_pos

def main() -> int:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    icon_path = os.path.join(BASE_DIR, "assets", "jarvis.ico")
    app.setWindowIcon(QIcon(icon_path))
    window = JarvisUI()
    from tray_manager import TrayManager

    tray_manager = TrayManager(window, icon_path, app)
    window.attach_tray(tray_manager)
    app.aboutToQuit.connect(tray_manager.shutdown)
    from features.reminders import ReminderNotifier

    window.reminder_notifier = ReminderNotifier(tray_manager, parent=window)
    window.reminder_notifier.start()
    window.show()
    QTimer.singleShot(0, window.capture_initial_window_geometry)
    # Lite/PRO: mandatory activation on the first start of an installed
    # build, PRO locks, and the guided tour after activation.
    from features.activation import run_first_start

    if not run_first_start(window, open_ui_settings(), tray_manager):
        tray_manager.shutdown()
        return 0
    if "--fullscreen" in sys.argv:
        # Keep this as a launch-time option so calibration can be repeated in
        # fullscreen without overwriting the accepted widget-mode profile.
        QTimer.singleShot(0, window.toggle_fullscreen_window)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
