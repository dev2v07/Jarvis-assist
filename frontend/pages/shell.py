"""Main window shell: sidebar, composer, chat page and page stack."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import *

from app.diagnostics import ui_trace as _ui_trace
from app.network import short_model_list, start_network_operation
from app.paths import BASE_DIR, resolve_commands_path
from autostart import is_enabled as windows_autostart_enabled
from chat_composer import ChatComposer
from features.settings.provider_dialog import AIProviderDialog
from features.settings.switch import ProviderSwitch
from features.chat.bridge import JarvisChatBridge
from features.chat.widgets import OpaqueWebSurface
from features.weather.widgets import WeatherCardFrame
from toggle_switch import ToggleSwitch


def build_main_ui(owner):

    root = QVBoxLayout(owner)
    root.setContentsMargins(0, 0, 0, 0)

    container = QFrame()
    container.setObjectName("container")
    # The application shell owns the normal window size.  Child pages
    # (including the fixed HUD and long Settings pages) must negotiate
    # their content inside it, never raise the top-level minimum size.
    container.setMinimumSize(0, 0)
    container.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
    owner.main_container = container
    owner.widget_chrome_widgets = []

    container_layout = QVBoxLayout(container)
    container_layout.setContentsMargins(30, 20, 16, 20)

    # ---------- HEADER ----------

    header = QHBoxLayout()

    title = QLabel("JARVIS ASSIST")
    title.setObjectName("title")
    owner.widget_chrome_widgets.append(title)

    header.addWidget(title)
    header.addStretch()

    btn_min = QPushButton()
    owner.fullscreen_button = QPushButton()
    btn_close = QPushButton()
    owner._window_minimize_button = btn_min
    owner._window_close_button = btn_close

    btn_min.setFixedSize(32, 32)
    owner.fullscreen_button.setFixedSize(32, 32)
    btn_close.setFixedSize(32, 32)
    btn_min.setIcon(QIcon(str(Path(BASE_DIR) / "assets" / "chevron-down.svg")))
    owner.fullscreen_button.setIcon(QIcon(str(Path(BASE_DIR) / "assets" / "полноэкранный.svg")))
    btn_close.setIcon(QIcon(str(Path(BASE_DIR) / "assets" / "close.svg")))
    btn_min.setIconSize(QSize(24, 24))
    btn_close.setIconSize(QSize(24, 24))
    btn_min.setToolTip("Свернуть")
    owner.fullscreen_button.setToolTip("Развернуть на весь экран")
    btn_close.setToolTip("Закрыть")
    btn_min.setAccessibleName("Свернуть окно")
    btn_close.setAccessibleName("Закрыть окно")
    owner.fullscreen_button.setAccessibleName("Полноэкранный режим")

    btn_close.setObjectName("closeBtn")
    owner.widget_chrome_widgets.extend([btn_min, owner.fullscreen_button, btn_close])

    btn_min.clicked.connect(owner.showMinimized)
    owner.fullscreen_button.clicked.connect(owner.toggle_fullscreen_window)
    btn_close.clicked.connect(owner.close)

    header.addWidget(btn_min)
    header.addWidget(owner.fullscreen_button)
    header.addWidget(btn_close)

    container_layout.addLayout(header)

    # ---------- MAIN ----------

    main = QHBoxLayout()
    main.setSpacing(25)

    # ---------- LEFT PANEL ----------

    left = QVBoxLayout()
    owner.sidebar_layout = left
    # Keep the sidebar compact enough for four pinned cards before the
    # recent-chat heading while preserving a small readable separation.
    left.setSpacing(8)

    owner.menu = QListWidget()
    owner.menu.setAttribute(Qt.WA_StyledBackground, True)
    owner.menu.setObjectName("menu")

    owner.menu.addItems([
        "АССИСТЕНТ",
        "НОВЫЙ ЧАТ",
        "ВОЗМОЖНОСТИ",
        "НАСТРОЙКИ"
    ])

    owner.menu.setFixedWidth(180)
    owner.menu.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    owner.menu.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    # The four navigation entries fit in a shorter block; reclaim the
    # unused vertical space so the pinned-chat section can show all four.
    owner.menu.setFixedHeight(180)
    owner.widget_chrome_widgets.append(owner.menu)

    left.addWidget(owner.menu)


    # ---------- PINNED CHATS ----------

    # заголовок закреплённых чатов; список ниже не прокручивается
    chats_title = QLabel("Закрепленные чаты")
    chats_title.setStyleSheet("color:#888; font-size:12px;")
    owner.widget_chrome_widgets.append(chats_title)

    left.addWidget(chats_title)

    owner.pinned_chats_list = QListWidget()
    owner.pinned_chats_list.setObjectName("pinnedChatList")
    owner.pinned_chats_list.setFrameShape(QFrame.Shape.NoFrame)
    owner.pinned_chats_list.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    owner.pinned_chats_list.setAutoFillBackground(False)
    owner.pinned_chats_list.setFixedWidth(240)
    owner.pinned_chats_list.setFixedHeight(125)
    owner.pinned_chats_list.setContentsMargins(0, 0, 0, 0)
    owner.pinned_chats_list.setViewportMargins(2, 0, 2, 0)
    owner.pinned_chats_list.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
    owner.pinned_chats_list.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    owner.pinned_chats_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    owner.pinned_chats_list.viewport().setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    owner.pinned_chats_list.viewport().setAutoFillBackground(False)
    owner.pinned_chats_list.viewport().setStyleSheet("background: transparent; border: none;")
    owner.pinned_chats_list.setContextMenuPolicy(Qt.CustomContextMenu)
    owner.pinned_chats_list.customContextMenuRequested.connect(
        lambda pos: owner.chat_menu(pos, owner.pinned_chats_list)
    )
    owner.pinned_chats_list.setSpacing(3)
    owner.pinned_chats_list.itemClicked.connect(owner.select_chat_item)
    owner.pinned_chats_list.viewport().installEventFilter(owner)
    owner.widget_chrome_widgets.append(owner.pinned_chats_list)
    left.addWidget(owner.pinned_chats_list)

    recent_title = QLabel("Недавние")
    recent_title.setStyleSheet("color:#888; font-size:12px;")
    owner.widget_chrome_widgets.append(recent_title)
    left.addWidget(recent_title)

    # список недавних чатов; прокручивается только эта область
    owner.chats_list = QListWidget()
    owner.chats_list.setObjectName("chatList")
    owner.chats_list.setFrameShape(QFrame.Shape.NoFrame)
    owner.chats_list.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    owner.chats_list.setAutoFillBackground(False)
    owner.chats_list.setFixedWidth(240)
    owner.chats_list.setContentsMargins(0, 0, 0, 0)
    owner.chats_list.setViewportMargins(2, 0, 2, 0)
    owner.chats_list.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)

    owner.chats_list.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
    owner.chats_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    owner.chats_list.viewport().setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    owner.chats_list.viewport().setAutoFillBackground(False)
    owner.chats_list.viewport().setStyleSheet("background: transparent; border: none;")
    owner.chats_list.setContextMenuPolicy(Qt.CustomContextMenu)
    owner.chats_list.customContextMenuRequested.connect(
        lambda pos: owner.chat_menu(pos, owner.chats_list)
    )
    # Recent chats take the remaining sidebar space in both window modes.
    # A fullscreen-only fixed height made the normal layout request 1090 px
    # while the shell was restoring to 850 px.
    owner.chats_list.setMinimumHeight(60)
    owner.chats_list.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
    owner.chats_list.setSpacing(3)
    owner.widget_chrome_widgets.append(owner.chats_list)
    owner.chats_list.viewport().installEventFilter(owner)

    owner.chats_list.itemClicked.connect(owner.select_chat_item)
    QTimer.singleShot(0, owner.load_chat_sessions)
    QTimer.singleShot(0, owner.load_chat_model)

    left.addWidget(owner.chats_list, 1)

    # ---------- USER PROFILE ----------

    profile_button = QPushButton()
    profile_button.setObjectName("profileCard")
    profile_button.setCursor(Qt.CursorShape.PointingHandCursor)
    profile_button.setFixedWidth(220)
    profile_button.setFixedHeight(66)
    profile_layout = QHBoxLayout(profile_button)
    profile_layout.setContentsMargins(10, 7, 10, 7)
    profile_layout.setSpacing(9)
    owner.profile_avatar = QLabel()
    owner.profile_avatar.setFixedSize(42, 42)
    owner.profile_avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
    owner.profile_avatar.setStyleSheet("border-radius:21px; background:rgba(0,235,245,0.22); color:white; font-size:18px; font-weight:bold;")
    profile_layout.addWidget(owner.profile_avatar)
    profile_identity = QVBoxLayout()
    profile_identity.setSpacing(0)
    owner.profile_name_label = QLabel()
    owner.profile_name_label.setObjectName("profileCardName")
    owner.profile_username_label = QLabel()
    owner.profile_username_label.setObjectName("profileCardUsername")
    profile_identity.addWidget(owner.profile_name_label)
    profile_identity.addWidget(owner.profile_username_label)
    profile_layout.addLayout(profile_identity, 1)
    # The existing profile affordance is the Account Panel entry point.
    # The legacy local profile editor remains available from Settings.
    profile_button.clicked.connect(owner.show_account_center)
    owner.profile_button = profile_button
    owner.widget_chrome_widgets.append(profile_button)
    owner._refresh_user_profile_card()

    tandem_footer = QLabel(
        '<a style="color:#ffffff;" href="https://tandemarketing.ru">© Разработано Tandem Marketing</a>'
    )
    tandem_footer.setObjectName("tandemFooter")
    tandem_footer.setOpenExternalLinks(True)
    tandem_footer.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
    tandem_footer.setCursor(Qt.CursorShape.PointingHandCursor)
    tandem_footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
    tandem_footer.setFixedWidth(240)
    tandem_footer.setFixedHeight(22)
    tandem_footer.setWordWrap(True)
    tandem_footer.setStyleSheet("font-size:11px;")
    owner.tandem_footer = tandem_footer
    owner.widget_chrome_widgets.append(tandem_footer)


    # ---------- TOGGLES ----------

    toggles = QFrame()
    toggles.setObjectName("miniCard")
    toggles.setFixedSize(180,80)
    owner.widget_chrome_widgets.append(toggles)

    t_layout = QVBoxLayout(toggles)

    row1 = QHBoxLayout()
    label1 = QLabel("Ассистент")
    label1.setStyleSheet("color:white; font-size:14px;")
    toggle1 = ToggleSwitch()
    toggle1.set_accent_color(owner.accent_color)
    toggle1.setChecked(True)
    owner.assistant_toggle = toggle1

    row1.addWidget(label1)
    row1.addStretch()
    row1.addWidget(toggle1)


    row2 = QHBoxLayout()
    label2 = QLabel("Микрофон")
    label2.setStyleSheet("color:white; font-size:14px;")
    toggle2 = ToggleSwitch()
    toggle2.set_accent_color(owner.accent_color)
    toggle2.setChecked(True)
    owner.microphone_toggle = toggle2
    owner.sidebar_toggles = [toggle1, toggle2]
    toggle1.toggled.connect(owner._assistant_toggle)
    toggle2.toggled.connect(owner._toggle_microphone_from_sidebar)

    row2.addWidget(label2)
    row2.addStretch()
    row2.addWidget(toggle2)

    t_layout.addLayout(row1)
    t_layout.addLayout(row2)


    # ---------- WEATHER ----------

    weather = WeatherCardFrame(owner)
    weather_settings = owner.widget_settings.get("weather", {})
    weather.setFixedSize(
        int(weather_settings.get("card_width", 220)),
        int(weather_settings.get("card_height", 110)),
    )
    owner.widget_chrome_widgets.append(weather)

    # Keep the icon inside the card; the previous layout-owned label had
    # no parent after switching to absolute visual positioning.
    owner.weather_icon = QLabel(weather)
    owner.weather_icon.setAlignment(Qt.AlignCenter)
    owner.weather_city_label = QLabel("Мурино", weather)
    owner.weather_temp_label = QLabel("--°C", weather)
    owner.weather_desc_label = QLabel("Загрузка...", weather)
    owner.weather_label = owner.weather_desc_label  # compatibility for error handling
    for label in (owner.weather_city_label, owner.weather_temp_label, owner.weather_desc_label):
        label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        label.setAttribute(Qt.WA_TransparentForMouseEvents)
    owner.weather_icon.setAttribute(Qt.WA_TransparentForMouseEvents)
    owner.weather_card = weather
    owner.apply_weather_card_settings()


    # ---------- LAYOUT ----------

    left.addStretch()

    # Keep weather where the profile card used to be, and place the
    # profile at the very bottom of the sidebar.
    left.addWidget(toggles)
    left.addWidget(weather)
    left.addWidget(profile_button)
    left.addWidget(tandem_footer)


    # ---------- CHAT ----------

    chat_frame = QFrame()
    owner.chat_frame = chat_frame
    chat_frame.setObjectName("chatFrame")

    chat_layout = QVBoxLayout(chat_frame)
    chat_layout.setContentsMargins(20, 20, 20, 20)
    chat_layout.setSpacing(0)

    # Crazy Tad native chat header: identity, provider/model context and
    # a dedicated settings entry point live above the message renderer.
    owner.chat_header = QFrame()
    owner.chat_header.setObjectName("chatHeader")
    owner.chat_header.setFixedHeight(64)
    header_layout = QHBoxLayout(owner.chat_header)
    header_layout.setContentsMargins(12, 8, 12, 8)
    header_layout.setSpacing(10)
    owner.chat_avatar = QLabel("J")
    owner.chat_avatar.setObjectName("chatAvatar")
    owner.chat_avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
    owner.chat_avatar.setFixedSize(40, 40)
    owner.chat_avatar.setCursor(Qt.CursorShape.PointingHandCursor)
    header_layout.addWidget(owner.chat_avatar)
    owner.chat_identity = QWidget(owner.chat_header)
    owner.chat_identity.setObjectName("chatIdentity")
    owner.chat_identity.setFixedWidth(430)
    chat_info = QVBoxLayout(owner.chat_identity)
    chat_info.setContentsMargins(0, 0, 0, 0)
    chat_info.setSpacing(0)
    title_row = QHBoxLayout()
    title_row.setSpacing(4)
    owner.chat_title = QLabel("JARVIS CHAT")
    owner.chat_title.setObjectName("chatTitle")
    owner.chat_title.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
    owner.chat_title.setAlignment(
        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
    )
    owner.chat_status_dot = QLabel()
    owner.chat_status_dot.setObjectName("chatStatusDot")
    owner.chat_status_dot.setFixedSize(10, 10)
    owner.chat_status_dot.setToolTip("Состояние Jarvis не определено")
    title_row.addWidget(owner.chat_title, 0, Qt.AlignmentFlag.AlignVCenter)
    title_row.addStretch(1)
    owner.chat_subtitle = QLabel("Провайдер: Ollama  |  Модель: по умолчанию")
    owner.chat_subtitle.setObjectName("chatSubtitle")
    for profile_widget in (owner.chat_header, owner.chat_avatar, owner.chat_title, owner.chat_status_dot, owner.chat_subtitle):
        profile_widget.installEventFilter(owner)
    chat_info.addLayout(title_row)
    model_status_row = QHBoxLayout()
    model_status_row.setContentsMargins(0, 0, 0, 0)
    model_status_row.setSpacing(15)
    model_status_row.addWidget(owner.chat_subtitle, 0, Qt.AlignmentFlag.AlignVCenter)
    model_status_row.addWidget(owner.chat_status_dot, 0, Qt.AlignmentFlag.AlignVCenter)
    model_status_row.addStretch(1)
    chat_info.addLayout(model_status_row)
    header_layout.addWidget(owner.chat_identity)
    header_layout.addStretch()
    owner.chat_model_combo = QComboBox()
    owner.chat_model_combo.setObjectName("modelCombo")
    owner.chat_model_combo.addItems(["Ollama", "Codex", "Claude", "FreeLLMAPI"])
    owner.chat_model_combo.setMinimumWidth(150)
    owner.chat_model_combo.currentTextChanged.connect(owner.on_chat_model_changed)
    header_layout.addWidget(owner.chat_model_combo)
    owner.chat_settings_button = QToolButton()
    owner.chat_settings_button.setObjectName("chatSettingsBtn")
    settings_icon = Path(BASE_DIR) / "assets" / "CHAT" / "icons" / "chat_settings.svg"
    owner.chat_settings_button.setIcon(QIcon(str(settings_icon)))
    owner.chat_settings_button.setIconSize(QSize(20, 20))
    owner.chat_settings_button.setToolTip("Настройки чата")
    owner.chat_settings_button.clicked.connect(owner.open_chat_settings)
    header_layout.addWidget(owner.chat_settings_button)
    # Show the provider/model the backend actually uses as soon as the UI
    # opens; otherwise a restart leaves the header on the previous/default
    # model until the user creates a new chat.
    QTimer.singleShot(0, owner.load_chat_model)
    chat_layout.addWidget(owner.chat_header)
    chat_layout.addSpacing(20)

    # IMPORTED CRAZY TAD CHAT FRONTEND

    owner.chat_view = QWebEngineView()
    owner.chat_view.setObjectName("jarvisChatWebView")
    owner.chat_view.page().setBackgroundColor(QColor("#121212"))
    chat_palette = owner.chat_view.palette()
    chat_palette.setColor(QPalette.ColorRole.Base, QColor("#121212"))
    chat_palette.setColor(QPalette.ColorRole.Window, QColor("#121212"))
    owner.chat_view.setPalette(chat_palette)
    owner.chat_view.setAutoFillBackground(True)
    owner.chat_view.settings().setAttribute(QWebEngineSettings.JavascriptEnabled, True)
    owner.chat_view.settings().setAttribute(QWebEngineSettings.LocalStorageEnabled, True)
    owner.chat_view.settings().setAttribute(QWebEngineSettings.LocalContentCanAccessRemoteUrls, True)
    owner.chat_channel = QWebChannel(owner.chat_view.page())
    owner.chat_bridge = JarvisChatBridge(owner)
    owner.chat_channel.registerObject("pywebchannel", owner.chat_bridge)
    owner.chat_view.page().setWebChannel(owner.chat_channel)
    owner.chat_view.loadFinished.connect(owner._on_chat_frontend_loaded)
    chat_html = Path(BASE_DIR) / "assets" / "CHAT" / "chat.html"
    owner.chat_view.setUrl(QUrl.fromLocalFile(str(chat_html.resolve())))
    # QtWebEngine's native compositor can expose its outermost right and
    # bottom device pixels at fractional Windows DPI.  Host it in an
    # opaque clipping surface and overscan those two edges outside the
    # visible rectangle instead of letting the desktop shine through.
    owner.chat_surface = OpaqueWebSurface(owner.chat_view)
    chat_layout.addWidget(owner.chat_surface, 1)

    owner.chat_composer_guard = QFrame()
    owner.chat_composer_guard.setObjectName("chatComposerGuard")
    owner.chat_composer_guard.setFixedHeight(20)
    owner.chat_composer_guard.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    owner.chat_composer_guard.setStyleSheet(
        "QFrame#chatComposerGuard{background:#121212; border:none;}"
    )
    chat_layout.addWidget(owner.chat_composer_guard)

    # ---------- CHAT COMPOSER ----------

    owner.composer = ChatComposer(
        os.path.join(BASE_DIR, "assets", "CHAT"),
        owner.accent_hex,
        owner,
    )
    owner.composer.send_requested.connect(owner.send_command)
    owner.composer.cancel_requested.connect(owner.cancel_chat_request)
    owner.composer.emote_requested.connect(owner.open_chat_emote_picker)
    owner.composer.voice_requested.connect(owner.toggle_voice_from_composer)
    owner.composer.voice_cancel_requested.connect(owner.cancel_voice_dictation)
    owner.composer.voice_chat_requested.connect(owner.toggle_voice_chat_from_composer)
    owner.composer.voice_chat_stop_requested.connect(owner.stop_voice_chat_from_composer)
    owner.composer.tool_requested.connect(owner.handle_composer_tool)
    chat_layout.addWidget(owner.composer)

    # ---------- PAGES ----------

    owner.pages = QStackedWidget()
    owner.pages.setMinimumSize(0, 0)
    owner.pages.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)

    # страница ассистента
    from pages.assistant.page import build_assistant_page

    assistant_page = build_assistant_page(owner)
    owner.pages.addWidget(assistant_page)

    # страница чата
    chat_page = QWidget()
    chat_page_layout = QVBoxLayout(chat_page)
    chat_page_layout.setContentsMargins(0,0,0,0)
    chat_page_layout.addWidget(chat_frame)

    owner.pages.addWidget(chat_page)

    # Keep the left navigation indices aligned with the stacked pages.
    history_page = QFrame()
    history_page.setObjectName("settingsCard")
    history_page.setMaximumWidth(960)
    # Dense surface: the shared translucent card let another window show
    # through and made the list hard to read.
    history_page.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    history_page.setStyleSheet(
        "QFrame#settingsCard { background-color: rgba(9, 12, 17, 242); }"
        "QLineEdit#historySearch { background: rgba(255,255,255,14); color: white; border: 1px solid rgba(0,170,255,90);"
        " border-radius: 9px; padding: 7px 10px; font-size: 13px; }"
        "QPushButton#historyArchiveToggle { background: transparent; color: #8fa6b5; border: 1px solid rgba(143,166,181,80);"
        " border-radius: 9px; padding: 6px 12px; }"
        "QPushButton#historyArchiveToggle:checked { color: white; border-color: #00aaff; background: rgba(0,170,255,40); }"
        "QToolButton#historyRowAction { background: transparent; color: #9fb3c2; border: 1px solid transparent;"
        " border-radius: 7px; padding: 3px 8px; font-size: 12px; }"
        "QToolButton#historyRowAction:hover { color: white; border-color: rgba(0,170,255,140); }"
        "QToolButton#historyRowDelete { background: transparent; color: #e38b95; border: 1px solid transparent;"
        " border-radius: 7px; padding: 3px 8px; font-size: 12px; }"
        "QToolButton#historyRowDelete:hover { color: white; border-color: #d94b5b; }"
    )
    history_layout = QVBoxLayout(history_page)
    history_layout.setContentsMargins(20, 20, 20, 20)
    history_layout.setSpacing(14)
    history_title = QLabel("ИСТОРИЯ ЧАТОВ")
    history_title.setObjectName("settingsCardTitle")
    history_layout.addWidget(history_title)
    history_toolbar = QHBoxLayout()
    history_hint = QLabel("Выберите чат, чтобы открыть его историю")
    history_hint.setObjectName("settingsHint")
    owner.history_hint = history_hint
    history_toolbar.addWidget(history_hint)
    history_toolbar.addStretch()
    owner.history_search = QLineEdit()
    owner.history_search.setObjectName("historySearch")
    owner.history_search.setPlaceholderText("Поиск по чатам")
    owner.history_search.setClearButtonEnabled(True)
    owner.history_search.setFixedWidth(240)
    owner.history_search.textChanged.connect(lambda _text: owner.render_history_sessions())
    history_toolbar.addWidget(owner.history_search)
    owner.history_archive_toggle = QPushButton("АРХИВ")
    owner.history_archive_toggle.setObjectName("historyArchiveToggle")
    owner.history_archive_toggle.setCheckable(True)
    owner.history_archive_toggle.setToolTip("Показать архивированные чаты")
    owner.history_archive_toggle.toggled.connect(lambda _checked: owner.render_history_sessions())
    history_toolbar.addWidget(owner.history_archive_toggle)
    refresh_history = QPushButton("ОБНОВИТЬ")
    refresh_history.setObjectName("historyRefresh")
    refresh_history.setFixedSize(92, 32)
    refresh_history.clicked.connect(owner.load_history_sessions)
    owner.refresh_history_button = refresh_history
    history_layout.addLayout(history_toolbar)
    owner.history_list = QListWidget()
    owner.history_list.setObjectName("historyList")
    owner.history_list.setFrameShape(QFrame.Shape.NoFrame)
    owner.history_list.setSpacing(6)
    owner.history_list.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    owner.history_list.setAutoFillBackground(False)
    owner.history_list.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
    owner.history_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    owner.history_list.viewport().setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    owner.history_list.viewport().setAutoFillBackground(False)
    owner.history_list.viewport().setObjectName("historyListViewport")
    owner.history_list.itemClicked.connect(owner.open_history_chat)
    history_layout.addWidget(owner.history_list, 1)
    history_actions = QHBoxLayout()
    history_actions.addWidget(refresh_history)
    history_actions.addStretch(1)
    history_layout.addLayout(history_actions)

    # страница настроек
    from pages.settings.page import build_settings_page

    settings_page, settings_nav, settings_stack, settings_scroll = build_settings_page(
        owner,
        history_page,
        container,
        start_network_operation=start_network_operation,
        short_model_list=short_model_list,
        ProviderSwitch=ProviderSwitch,
        AIProviderDialog=AIProviderDialog,
        _ui_trace=_ui_trace,
        windows_autostart_enabled=windows_autostart_enabled,
        resolve_commands_path=resolve_commands_path,
    )
    settings_stack.layout().setAlignment(history_page, Qt.AlignLeft | Qt.AlignTop)

    from pages.devices.page import build_devices_page

    devices_page = build_devices_page(owner)
    owner.pages.addWidget(settings_page)
    owner.pages.addWidget(devices_page)
    QTimer.singleShot(350, owner.position_settings_header)

    # страница команд
    commands_page = QWidget()
    commands_layout = QVBoxLayout(commands_page)
    commands_layout.addWidget(QLabel("НАСТРОЙКИ"))
    owner.pages.addWidget(commands_page)

    # GAME COACH is a separate floating window, created lazily on first
    # activation.  The main Jarvis widget must never be replaced by it.
    # The TECH-A animation used to start in its Game visual state; the
    # functional mode starts in Desk, so align the existing animation.
    owner._apply_visual_mode(False)

    main.addLayout(left)
    main.addWidget(owner.pages)

    container_layout.addLayout(main)

    root.addWidget(container)

    owner.apply_styles()
