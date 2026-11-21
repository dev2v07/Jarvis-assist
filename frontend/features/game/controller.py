"""GAME COACH window, session/history and game-page UI."""

from __future__ import annotations

import html
import json
import os
import re
import uuid
from pathlib import Path

try:
    import winreg
except ImportError:  # non-Windows test environments
    winreg = None

from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import *

from app.api import API_ROOT
from app.diagnostics import ui_trace as _ui_trace
from features.game.window import GameCoachWindow, GameHeaderBar


class GameMixin:
    """GAME-mode behavior mixed into JarvisUI."""

    def _game_surface_stylesheet(self) -> str:
        settings = getattr(self, "visual_settings", {}) or {}
        glass_enabled = bool(settings.get("glass_enabled", True))
        opacity = max(0, min(100, int(settings.get("window_opacity", 100) or 100)))
        alpha = round((235 if glass_enabled else 255) * opacity / 100)
        soft = max(alpha - 12, 0)
        color = QColor(str(getattr(self, "accent_hex", "#00AAFF")))
        if not color.isValid():
            color = QColor("#00AAFF")
        red, green, blue = color.red(), color.green(), color.blue()
        return (
            "QFrame#gamePanel {"
            "background: qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            f"stop:0 rgba(18,24,32,{alpha}),"
            f"stop:0.45 rgba(11,17,24,{soft}),"
            f"stop:1 rgba(20,30,40,{alpha}));"
            f"border: 1px solid rgba({red},{green},{blue},150);"
            "border-radius: 18px;"
            "}"
            "QPushButton#gameWindowBtn {"
            "background: rgba(255,255,255,14);"
            "color: #eaf6ff;"
            "border: 1px solid rgba(255,255,255,35);"
            "border-radius: 8px;"
            "font-size: 13px;"
            "}"
            f"QPushButton#gameWindowBtn:hover {{ background: rgba({red},{green},{blue},90); }}"
            f"QPushButton#gameWindowBtn:focus {{ border-color: {color.name()}; }}"
        )

    def _apply_game_accent(self) -> None:
        color = QColor(str(getattr(self, "accent_hex", "#00AAFF")))
        if not color.isValid():
            color = QColor("#00AAFF")
        red, green, blue = color.red(), color.green(), color.blue()
        accent = color.name()
        border = f"rgba({red},{green},{blue},150)"
        soft = f"rgba({red},{green},{blue},85)"
        fill = f"rgba({red},{green},{blue},28)"
        self.game_panel.setStyleSheet(self._game_surface_stylesheet())
        self.game_selector.setStyleSheet(
            f"QComboBox#gameSelector {{ background: rgba(255,255,255,16); color:#eaf6ff; "
            f"border:1px solid {border}; border-radius:9px; padding:7px 10px; min-height:22px; }}"
            "QComboBox#gameSelector QAbstractItemView { background:#12151c; color:#eaf6ff; "
            f"selection-background-color:{accent}; }}"
        )
        for button in getattr(self, "game_action_buttons", []):
            button.setStyleSheet(
                f"QPushButton#gameAction {{ background:{fill}; color:#eaf6ff; "
                f"border:1px solid {soft}; border-radius:9px; padding:7px 10px; }}"
                f"QPushButton#gameAction:hover {{ background:{soft}; }}"
            )
        self.game_chat_view.setStyleSheet(
            f"QTextBrowser#gameChat {{ background: rgba(0,0,0,61); color:#e9f4ff; "
            f"border:1px solid {soft}; border-radius:12px; padding:8px; font-size:13px; }}"
        )
        self.game_composer.setStyleSheet(
            f"QFrame#gameComposer {{ background: rgba(0,0,0,90); "
            f"border:1px solid {border}; border-radius:20px; }}"
        )
        self.game_input.setStyleSheet(
            "QPlainTextEdit#gameInput { background: transparent; color:#eaf6ff; "
            "border:none; padding:4px; font-size:13px; }"
        )
        self.game_send_button.setStyleSheet(
            f"QPushButton#gameSend {{ background:{accent}; color:#ffffff; border:none; "
            "border-radius:18px; font-size:18px; font-weight:700; padding:0; }"
            f"QPushButton#gameSend:hover {{ background:{color.lighter(115).name()}; }}"
        )

    def _game_library(self) -> list[str]:
        cached = getattr(self, "_game_library_cache", None)
        if cached is not None:
            return list(cached)
        names: set[str] = set()
        steam_roots = []
        for base in (
            os.environ.get("ProgramFiles(x86)"),
            os.environ.get("ProgramFiles"),
        ):
            if base:
                steam_roots.append(Path(base) / "Steam")
        for root in steam_roots:
            libraries = [root]
            library_file = root / "steamapps" / "libraryfolders.vdf"
            try:
                text = library_file.read_text(encoding="utf-8", errors="replace")
            except OSError:
                text = ""
            libraries.extend(Path(value) for value in re.findall(r'"path"\s+"([^"]+)"', text))
            for library in libraries:
                steamapps = library / "steamapps"
                for manifest in steamapps.glob("appmanifest_*.acf"):
                    try:
                        content = manifest.read_text(encoding="utf-8", errors="replace")
                    except OSError:
                        continue
                    match = re.search(r'"name"\s+"([^"]+)"', content)
                    if match:
                        names.add(match.group(1).strip())
        epic_manifests = (
            Path(os.environ.get("ProgramData", r"C:\ProgramData"))
            / "Epic" / "EpicGamesLauncher" / "Data" / "Manifests"
        )
        for item in epic_manifests.glob("*.item"):
            try:
                data = json.loads(item.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            name = str(data.get("DisplayName") or "").strip()
            if name and data.get("LaunchExecutable"):
                names.add(name)
        skip = ("steamworks", "proton", "steam linux runtime", "steamvr", "unreal engine")
        names = {
            name for name in names
            if name and not any(token in name.lower() for token in skip)
        }
        known_tokens = (
            "raft", "subnautica", "dota", "counter-strike", "cs2", "valorant",
            "minecraft", "elden ring", "witcher", "cyberpunk", "grand theft",
            "red dead", "battlefield", "call of duty", "apex legends", "fortnite",
            "overwatch", "diablo", "world of warcraft", "stalker", "metro",
            "assassin", "far cry", "rocket league", "pubg", "terraria", "roblox",
            "warframe", "destiny", "rainbow six", "rust", "dayz", "arma",
            "total war", "civilization", "age of empires", "fifa", "nba 2k",
            "forza", "halo", "sea of thieves", "starfield", "baldur", "hogwarts",
            "resident evil", "god of war", "spider-man", "horizon", "death stranding",
            "mafia", "watch dogs", "ghost recon", "division", "path of exile",
            "lost ark", "genshin", "honkai", "wuthering", "tarkov", "squad",
            "hell let loose", "phasmophobia", "lethal company", "palworld",
            "valheim", "sons of the forest", "green hell", "the forest",
            "project zomboid", "7 days to die", "factorio", "satisfactory",
            "cities skylines", "anno", "frostpunk", "crusader kings",
            "europa universalis", "stellaris", "hearts of iron",
        )
        if winreg is not None:
            non_game_publishers = (
                "cymatics", "native instruments", "waves", "fabfilter", "izotope",
                "steinberg", "adobe", "autodesk", "jetbrains", "microsoft", "google",
                "apple", "output", "plugin alliance", "slate digital",
            )
            registry_roots = (
                (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
                (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
                (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
            )
            for hive, path in registry_roots:
                try:
                    root_key = winreg.OpenKey(hive, path)
                except OSError:
                    continue
                with root_key:
                    index = 0
                    while True:
                        try:
                            subkey_name = winreg.EnumKey(root_key, index)
                        except OSError:
                            break
                        index += 1
                        try:
                            subkey = winreg.OpenKey(root_key, subkey_name)
                        except OSError:
                            continue
                        with subkey:
                            def value(name):
                                try:
                                    return str(winreg.QueryValueEx(subkey, name)[0])
                                except OSError:
                                    return ""
                            display = value("DisplayName").strip()
                            publisher = value("Publisher").strip().lower()
                            location = value("InstallLocation").strip().lower()
                            if not display:
                                continue
                            if any(token in publisher for token in non_game_publishers):
                                continue
                            lowered = display.lower()
                            if any(token in lowered for token in ("sample pack", "plugin", "preset", "kontakt")):
                                continue
                            looks_like_game = any(token in lowered for token in known_tokens)
                            if not looks_like_game and location:
                                looks_like_game = any(
                                    marker in location
                                    for marker in ("\\games\\", "\\steamapps\\", "\\epic games\\", "\\gog games\\")
                                )
                            if looks_like_game:
                                names.add(display)
        games = sorted(names, key=str.lower)
        self._game_library_cache = games
        return list(games)

    def _build_game_page(self, window_controls=False):
        """GAME COACH content used by the independent floating window."""
        page = QWidget()
        page.setObjectName("gameWorkspace")
        page.setStyleSheet("""
            QWidget#gameWorkspace { background: transparent; }
            QLabel#gameTitle {
                color: #eaf6ff; font-size: 15px; font-weight: 800;
                letter-spacing: 0.2px;
            }
            QLabel#gameHint { color: rgba(220, 240, 255, 170); font-size: 12px; }
            QLabel#gameStatus { color: #00c8ff; font-size: 12px; font-weight: 700; }
            QLabel#gameFieldLabel { color: rgba(230, 245, 255, 200); font-size: 12px; }
            QComboBox#gameSelector {
                background: rgba(255, 255, 255, 16);
                color: #eaf6ff;
                border: 1px solid rgba(0, 170, 255, 120);
                border-radius: 9px;
                padding: 7px 10px;
                min-height: 22px;
            }
            QComboBox#gameSelector QAbstractItemView {
                background: #12151c; color: #eaf6ff;
                selection-background-color: #00aaff;
            }
            QTextBrowser#gameChat {
                background: rgba(0, 0, 0, 61);
                color: #e9f4ff;
                border: 1px solid rgba(255, 255, 255, 22);
                border-radius: 12px;
                padding: 10px;
                font-size: 14px;
            }
            QPlainTextEdit#gameInput {
                background: rgba(255, 255, 255, 16);
                color: #eaf6ff;
                border: 1px solid rgba(0, 170, 255, 110);
                border-radius: 11px;
                padding: 8px 10px;
                font-size: 14px;
            }
            QPushButton#gameAction {
                background: rgba(0, 170, 255, 28);
                color: #dff4ff;
                border: 1px solid rgba(0, 170, 255, 120);
                border-radius: 9px;
                padding: 8px 14px;
            }
            QPushButton#gameAction:hover { background: rgba(0, 170, 255, 70); }
            QPushButton#gameSend {
                background: #00aaff; color: #ffffff; border: none;
                border-radius: 20px; padding: 0px; font-weight: 700;
                font-size: 20px;
            }
            QPushButton#gameSend:hover { background: #32c8ff; }
            QPushButton#gameBack {
                background: rgba(255, 255, 255, 16);
                color: #eaf6ff;
                border: 1px solid rgba(255, 255, 255, 40);
                border-radius: 9px;
                padding: 8px 14px;
            }
            QPushButton#gameBack:hover { background: rgba(255, 255, 255, 30); }
        """)

        root = QVBoxLayout(page)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        panel = QFrame()
        panel.setObjectName("gamePanel")
        self.game_panel = panel
        panel.setStyleSheet(self._game_surface_stylesheet())
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(12, 10, 12, 10)
        panel_layout.setSpacing(8)

        self.game_header = GameHeaderBar()
        self.game_header.setObjectName("gameHeader")
        header = QVBoxLayout(self.game_header)
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(6)
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        title = QLabel("JARVIS / GAME COACH")
        title.setObjectName("gameTitle")
        title_row.addWidget(title)
        title_row.addStretch(1)
        if window_controls:
            close_control = QPushButton("✕")
            close_control.setObjectName("gameWindowBtn")
            close_control.setToolTip("Закрыть")
            close_control.setFixedSize(28, 26)
            close_control.setCursor(Qt.CursorShape.PointingHandCursor)
            close_control.clicked.connect(lambda: self.window().close())
            title_row.addWidget(close_control)
        header.addLayout(title_row)
        status_row = QHBoxLayout()
        status_row.setSpacing(8)
        self.game_status_label = QLabel("● GAME MODE")
        self.game_status_label.setObjectName("gameStatus")
        self.game_status_label.setWordWrap(True)
        status_row.addWidget(self.game_status_label, 1)
        header.addLayout(status_row)
        panel_layout.addWidget(self.game_header)

        hint = QLabel("GAME 1.0 · выберите игру и спросите тренера.")
        hint.setObjectName("gameHint")
        hint.setWordWrap(True)
        panel_layout.addWidget(hint)

        selector_row = QHBoxLayout()
        selector_row.setSpacing(8)
        selector_label = QLabel("ИГРА:")
        selector_label.setObjectName("gameFieldLabel")
        selector_row.addWidget(selector_label)
        self.game_selector = QComboBox()
        self.game_selector.setObjectName("gameSelector")
        self.game_selector.setEditable(True)
        self.game_selector.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        games = list(self._game_library()) if hasattr(self, "_game_library") else list(self.GAME_PRESETS)
        if not games:
            games = list(self.GAME_PRESETS)
        if self._game_name and self._game_name not in games:
            games.insert(0, self._game_name)
        self.game_selector.addItems(games)
        self.game_selector.setMinimumWidth(180)
        self.game_selector.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.game_selector.currentTextChanged.connect(self._on_game_changed)
        if not self._game_name and games:
            self._game_name = games[0]
            self.game_selector.setCurrentText(games[0])
            self.ui_settings.setValue("game_name", self._game_name)
        selector_row.addWidget(self.game_selector, 1)
        panel_layout.addLayout(selector_row)

        quick_grid = QGridLayout()
        quick_grid.setHorizontalSpacing(8)
        quick_grid.setVerticalSpacing(7)
        self.game_action_buttons = []
        for index, (label, kind) in enumerate((
            ("СОВЕТЫ", "advice"),
            ("ТАКТИКА", "tactics"),
            ("ПРОХОЖДЕНИЕ", "walkthrough"),
            ("АНАЛИЗ СИТУАЦИИ", "situation"),
        )):
            button = QPushButton(label)
            button.setObjectName("gameAction")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, value=kind: self._game_quick_action(value))
            quick_grid.addWidget(button, index // 2, index % 2)
            self.game_action_buttons.append(button)
        panel_layout.addLayout(quick_grid)

        self.game_chat_view = QTextBrowser()
        self.game_chat_view.setObjectName("gameChat")
        self.game_chat_view.setOpenExternalLinks(True)
        self.game_chat_view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        panel_layout.addWidget(self.game_chat_view, 1)

        # Composer: one glass pill contains both the input and the round send
        # button, matching the main Jarvis chat composer.
        self.game_composer = QFrame()
        self.game_composer.setObjectName("gameComposer")
        composer_row = QHBoxLayout(self.game_composer)
        composer_row.setContentsMargins(12, 6, 6, 6)
        composer_row.setSpacing(6)
        self.game_input = QPlainTextEdit()
        self.game_input.setObjectName("gameInput")
        self.game_input.setFrameStyle(QFrame.Shape.NoFrame)
        self.game_input.setPlaceholderText("Спросите тренера…")
        self.game_input.setFixedHeight(44)
        composer_row.addWidget(self.game_input, 1)
        self.game_send_button = QPushButton("↑")
        self.game_send_button.setObjectName("gameSend")
        self.game_send_button.setAccessibleName("Отправить")
        self.game_send_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.game_send_button.setFixedSize(36, 36)
        self.game_send_button.setToolTip("Отправить сообщение")
        self.game_send_button.clicked.connect(lambda: self._send_game_message())
        composer_row.addWidget(self.game_send_button, 0, Qt.AlignmentFlag.AlignVCenter)
        panel_layout.addWidget(self.game_composer)

        open_shortcut = QShortcut(QKeySequence("Ctrl+Return"), self.game_input)
        open_shortcut.activated.connect(lambda: self._send_game_message())

        root.addWidget(panel, 1)
        self._apply_game_accent()
        self._game_render_welcome()
        return page

    def _game_render_welcome(self):
        self.game_chat_view.setHtml(
            "<div style='color:#9fd8ef; font-size:13px; line-height:150%;'>"
            "<b>GAME COACH готов.</b><br>"
            "Выберите игру и задайте вопрос — советы, тактика, прохождение, "
            "разбор ситуации или обычный диалог.<br>"
            "История этого режима хранится отдельно от обычного Jarvis Chat."
            "</div>"
        )

    def _apply_visual_mode(self, game_mode: bool) -> None:
        """Drive the existing TECH-A layers without changing the animation.

        Desk is the static/rotator-free HUD; Game Mode owns the rotating
        layers.  This is the inverse of the old placeholder mapping, which
        made the functional mode and the visible motion disagree.
        """
        animation = getattr(getattr(self, "hud", None), "animation", None)
        if animation is None:
            return
        animation.rotator_visible = bool(game_mode)
        animation.rotator_enabled = bool(game_mode)
        _ui_trace(
            "visual_mode.changed",
            game_mode=bool(game_mode),
            rotator_visible=animation.rotator_visible,
        )

    def toggle_game_mode(self) -> str:
        if self._game_mode_active or (
            self.game_window is not None and self.game_window.isVisible()
        ):
            self.exit_game_mode()
            return "DESK MODE"
        self.enter_game_mode()
        return "GAME MODE"

    def enter_game_mode(self) -> None:
        if self._game_mode_active:
            return
        self._game_mode_active = True
        self._apply_visual_mode(True)
        window = self._create_game_window()
        self.game_selector.blockSignals(True)
        self.game_selector.setCurrentText(self._game_name)
        self.game_selector.blockSignals(False)
        self._set_game_status(
            f"Игра: {self._game_name}" if self._game_name else "Игра не выбрана"
        )
        if hasattr(self, "assistant_label"):
            self.assistant_label.setText("GAME MODE")
        if getattr(window, "_restore_maximized", False):
            window.showMaximized()
        else:
            window.show()
        window.raise_()
        window.activateWindow()
        self._ensure_game_session()

    def exit_game_mode(self) -> None:
        window_visible = self.game_window is not None and self.game_window.isVisible()
        if not self._game_mode_active and not window_visible:
            return
        self._save_game_window_geometry()
        self._game_mode_active = False
        self._apply_visual_mode(False)
        if self.game_window is not None:
            self.game_window.hide()
        if hasattr(self, "assistant_label"):
            self.assistant_label.setText("DESK MODE")

    def _deactivate_game_mode_from_window(self) -> None:
        """Called by GameCoachWindow.closeEvent (X button / window close)."""
        self._game_mode_active = False
        self._apply_visual_mode(False)
        if hasattr(self, "assistant_label"):
            self.assistant_label.setText("DESK MODE")

    def _create_game_window(self):
        if self.game_window is None:
            window = GameCoachWindow(self)
            self.game_window = window
            self._restore_game_window_geometry()
        return self.game_window

    def _game_target_screen(self):
        screen = QGuiApplication.screenAt(self.geometry().center())
        return screen or self.screen() or QGuiApplication.primaryScreen()

    def _restore_game_window_geometry(self) -> None:
        window = self.game_window
        if window is None:
            return
        screen = self._game_target_screen()
        available = screen.availableGeometry() if screen else QRect(0, 0, 1280, 800)
        geometry = self.ui_settings.value("game_window_geometry")
        restored = False
        if isinstance(geometry, QByteArray) and not geometry.isEmpty():
            restored = bool(window.restoreGeometry(geometry))
        rect = self.ui_settings.value("game_window_rect")
        if isinstance(rect, list) and len(rect) == 4:
            try:
                x, y, width, height = (int(value) for value in rect)
            except (TypeError, ValueError):
                rect = None
            else:
                window.setGeometry(x, y, max(300, width), max(440, height))
                restored = True
        if restored:
            self._clamp_game_window_to_screen(window)
        else:
            width = 340
            height = min(1200, max(440, available.height() - 30))
            window.resize(width, height)
            window.move(
                available.right() - width - 40,
                available.top() + max(20, (available.height() - height) // 2),
            )
            self._clamp_game_window_to_screen(window)
        maximized = str(
            self.ui_settings.value("game_window_maximized", "false")
        ).lower()
        window._restore_maximized = maximized in {"1", "true", "yes", "on"}

    def _clamp_game_window_to_screen(self, window) -> None:
        frame = window.frameGeometry()
        screen = QGuiApplication.screenAt(frame.center()) or self._game_target_screen()
        if screen is None:
            return
        available = screen.availableGeometry()
        width = min(max(300, frame.width()), available.width())
        height = min(max(440, frame.height()), available.height())
        x = max(available.left(), min(frame.x(), available.right() - width + 1))
        y = max(available.top(), min(frame.y(), available.bottom() - height + 1))
        if (x, y, width, height) != (frame.x(), frame.y(), frame.width(), frame.height()):
            window.setGeometry(x, y, width, height)

    def _save_game_window_geometry(self) -> None:
        window = getattr(self, "game_window", None)
        if window is None or window.isMinimized():
            return
        self.ui_settings.setValue("game_window_geometry", window.saveGeometry())
        normal = window.normalGeometry() if window.isMaximized() else window.geometry()
        self.ui_settings.setValue(
            "game_window_rect",
            [normal.x(), normal.y(), normal.width(), normal.height()],
        )
        self.ui_settings.setValue(
            "game_window_maximized", str(bool(window.isMaximized())).lower()
        )
        self.ui_settings.sync()

    def _set_game_status(self, text: str, error: bool = False) -> None:
        prefix = "⚠ " if error else "● "
        self.game_status_label.setText(prefix + str(text or ""))
        color = "#ff5d6c" if error else str(getattr(self, "accent_hex", "#00AAFF"))
        self.game_status_label.setStyleSheet(
            f"color: {color}; font-size: 12px; font-weight: 700;"
        )

    def _game_session_games(self) -> dict:
        raw = self.ui_settings.value("game_session_games", "{}")
        try:
            value = json.loads(raw) if isinstance(raw, str) else raw
        except (TypeError, ValueError, json.JSONDecodeError):
            return {}
        return value if isinstance(value, dict) else {}

    def _remember_game_for_session(self, chat_id: str, name: str) -> None:
        if not chat_id:
            return
        mapping = self._game_session_games()
        mapping[str(chat_id)] = str(name or "")
        self.ui_settings.setValue(
            "game_session_games", json.dumps(mapping, ensure_ascii=False)
        )
        self.ui_settings.sync()

    def _restore_game_for_session(self, chat_id: str) -> str:
        return str(self._game_session_games().get(str(chat_id), "") or "")

    def _on_game_changed(self, text) -> None:
        name = str(text or "").strip()
        self._game_name = name
        self.ui_settings.setValue("game_name", name)
        if self._game_chat_id:
            self._remember_game_for_session(self._game_chat_id, name)
        if hasattr(self, "game_status_label"):
            self._set_game_status(f"Игра: {name}" if name else "Игра не выбрана")

    def _game_quick_action(self, kind: str) -> None:
        game = self._game_name.strip()
        if not game:
            self._set_game_status("Сначала выберите игру", error=True)
            self.game_selector.setFocus()
            return
        if kind == "situation":
            self.game_input.setPlainText(f"Проанализируй мою игровую ситуацию в {game}: ")
            self.game_input.setFocus()
            return
        if kind == "chat":
            self.game_input.setPlainText(f"Давай обсудим игру {game}: ")
            self.game_input.setFocus()
            return
        prompts = {
            "advice": (
                f"Дай 3 конкретных совета по игре {game} для игрока среднего уровня. "
                "Коротко, по пунктам."
            ),
            "tactics": (
                f"Предложи тактику для {game}: как действовать в типичном матче. "
                "По шагам, с приоритетами."
            ),
            "walkthrough": (
                f"Помоги с прохождением {game}: что делать на старте и каких ошибок "
                "избегать. Краткий план."
            ),
        }
        prompt = prompts.get(kind)
        if not prompt:
            return
        self._send_game_message(prompt)

    def _ensure_game_session(self) -> None:
        self._game_history_generation += 1
        generation = self._game_history_generation

        def checked(data):
            if generation != self._game_history_generation:
                return
            sessions = data.get("sessions") if isinstance(data, dict) else None
            ids = {
                str(item.get("id") or "")
                for item in (sessions or [])
                if isinstance(item, dict)
            }
            if self._game_chat_id and self._game_chat_id in ids:
                self._load_game_history(self._game_chat_id, create_on_missing=False)
                return
            # The saved id was deleted (history returns an empty list for a
            # missing chat, not 404), so start one fresh GAME session.
            self._game_chat_id = ""
            self.ui_settings.remove("game_chat_id")
            self.ui_settings.sync()
            self._game_session_ready = False
            self._create_game_session()

        def failed(_error):
            if generation != self._game_history_generation:
                return
            self._game_failure("Не удалось проверить игровую сессию")

        self._run_network_operation("sessions", checked, failed)

    def _create_game_session(self) -> None:
        def created(data):
            chat_id = str((data or {}).get("id") or "")
            if not chat_id:
                self._game_failure("Backend не вернул игровую сессию")
                return
            self._game_chat_id = chat_id
            self.ui_settings.setValue("game_chat_id", chat_id)
            self.ui_settings.sync()
            self._remember_game_for_session(chat_id, self._game_name)
            self._game_session_ready = True
            self._game_render_welcome()
            self._set_game_status("GAME-сессия готова")
            pending = self._game_pending_message
            self._game_pending_message = ""
            if pending:
                self._send_game_message(pending)

        def failed(error):
            self._game_failure(f"Не удалось создать игровую сессию: {error}")

        self._run_network_operation(
            "session-create",
            created,
            failed,
            payload={"title": "GAME COACH", "mode": "GAME"},
        )

    def _load_game_history(self, chat_id: str, *, create_on_missing: bool = False) -> None:
        self._game_history_generation += 1
        generation = self._game_history_generation
        self._set_game_status("Загрузка игровой истории…")

        def loaded(data):
            if generation != self._game_history_generation:
                return
            messages = data.get("messages") if isinstance(data, dict) else None
            if not isinstance(messages, list):
                self._game_failure("Backend вернул некорректную историю GAME")
                return
            self._game_session_ready = True
            self._render_game_history(messages)
            self._set_game_status(
                f"Игра: {self._game_name}" if self._game_name else "GAME-сессия готова"
            )

        def failed(api_failure):
            if generation != self._game_history_generation:
                return
            if create_on_missing and getattr(api_failure, "status", None) == 404:
                self._game_chat_id = ""
                self.ui_settings.remove("game_chat_id")
                self.ui_settings.sync()
                self._create_game_session()
                return
            message = str(getattr(api_failure, "user_message", "") or "").strip()
            self._game_failure("Не удалось загрузить историю GAME" + (f": {message}" if message else ""))

        self._run_network_operation(
            "chat-history",
            loaded,
            lambda _error: None,
            params={
                "chat_id": str(chat_id),
                "limit": 100,
                "latest": "true",
            },
            failure_callback=failed,
        )

    def _render_game_history(self, messages) -> None:
        self._game_history_generation += 0
        if not messages:
            self._game_render_welcome()
            return
        self.game_chat_view.clear()
        for item in messages:
            if not isinstance(item, dict):
                continue
            self._append_game_message(
                str(item.get("role") or ""), str(item.get("content") or "")
            )

    def _append_game_message(self, role: str, content: str, error: bool = False) -> None:
        text = html.escape(str(content or "")).replace("\n", "<br>")
        if not text:
            return
        is_user = role == "user"
        label = "ВЫ" if is_user else "GAME COACH"
        align = "right" if is_user else "left"
        background = "rgba(0, 170, 255, 75)" if is_user else "rgba(255, 255, 255, 20)"
        label_color = "#9fe8ff" if not error else "#ff9aa4"
        self.game_chat_view.append(
            f"<div style='margin:8px 0; text-align:{align};'>"
            f"<span style='color:{label_color}; font-size:11px;'>{label}</span><br>"
            f"<span style='background-color:{background}; color:#f2fbff; "
            f"padding:6px 10px;'>{text}</span>"
            f"</div>"
        )

    def _game_failure(self, message: str) -> None:
        self._game_session_ready = False
        self._set_game_status(message, error=True)
        self._append_game_message("assistant", message, error=True)

    def _send_game_message(self, text=None) -> None:
        if text is None:
            text = self.game_input.toPlainText()
        text = str(text or "").strip()
        if not text or self._game_request_in_flight:
            return
        if not self._game_chat_id:
            self._game_pending_message = text
            self._set_game_status("Подготовка игровой сессии…")
            self._ensure_game_session()
            return

        self.game_input.clear()
        self._append_game_message("user", text)
        self._game_request_in_flight = True
        self.game_send_button.setEnabled(False)
        self._set_game_status("Игровой тренер готовит ответ…")

        game = self._game_name.strip()
        base_instructions = str(
            self.ui_settings.value("custom_instructions", "") or ""
        ).strip()
        game_context = f"Активная игра: {game or 'не выбрана'}."
        custom = "\n".join(
            part for part in (base_instructions, "Режим GAME COACH.", game_context) if part
        )
        payload = {
            "message": text,
            "chat_id": self._game_chat_id,
            "turn_id": str(uuid.uuid4()),
            "custom_instructions": custom,
            "preferred_address": str(self.ui_settings.value("preferred_address", "") or ""),
            "chat_system_prompt": str(self.ui_settings.value("chat_system_prompt", "") or ""),
        }

        def success(data):
            self._game_request_in_flight = False
            self.game_send_button.setEnabled(True)
            response = str((data or {}).get("response") or "").strip()
            if response:
                self._append_game_message("assistant", response)
                self._set_game_status(
                    f"Игра: {game}" if game else "GAME COACH"
                )
            else:
                self._game_failure("Игровой тренер не вернул ответ")

        def failed(error):
            self._game_request_in_flight = False
            self.game_send_button.setEnabled(True)
            self._game_failure(f"Не удалось получить ответ: {error}")

        self._run_network_operation("chat-send", success, failed, payload=payload)
