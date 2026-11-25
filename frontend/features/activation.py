"""First-run activation, PRO locks and the guided tour of the main window.

Flow on start (``run_first_start``):

1. read /api/edition;
2. an installed build that is not activated shows the mandatory
   ActivationDialog: sign in to the jarvis-assist.pro cabinet with Google or
   Telegram, enter the key from the purchase e-mail, choose autostart.
   Closing the dialog closes Jarvis;
3. Lite locks are attached to the already-built window;
4. after the first activation (or once per new version for existing users)
   a short guided tour asks the user to press specific buttons and explains
   what each one does.
"""

from __future__ import annotations

import threading
import webbrowser

import requests
from PySide6.QtCore import QEvent, QObject, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QRegion
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from app.api import API_ROOT
from features import edition

SITE_URL = "https://jarvis-assist.pro"
TOUR_SETTINGS_KEY = "onboarding/tour_done_version"

# ---------------------------------------------------------------------------
# Voice: pre-generated Fish (Jarvis voice) WAVs shipped in
# frontend/assets/onboarding_voice (backend/voice_engine/generate_onboarding_wavs.py).
# A phrase plays only when the manifest text equals the on-screen text, so an
# edited hint never plays stale audio.  JARVIS_ONBOARDING_VOICE=0 mutes it.
# ---------------------------------------------------------------------------

ACTIVATION_PHRASES = {
    "activation_login": "Добро пожаловать, сэр. Я Джарвис. Чтобы начать, войдите в личный кабинет через Google или Telegram. Вход откроется в браузере.",
    "activation_key": "Отлично. Теперь введите ключ активации из письма после покупки.",
    "activation_done_lite": "Джарвис Лайт активирован. Спасибо за покупку, сэр. Сейчас я покажу главные кнопки.",
    "activation_done_pro": "Джарвис Про активирован. Спасибо за покупку, сэр. Сейчас я покажу главные кнопки.",
}


def _voice_dir():
    from pathlib import Path

    try:
        from app.paths import BASE_DIR

        return Path(BASE_DIR) / "assets" / "onboarding_voice"
    except Exception:
        return Path(__file__).resolve().parents[1] / "assets" / "onboarding_voice"


_voice_manifest: dict | None = None


def voice_manifest() -> dict:
    global _voice_manifest
    if _voice_manifest is None:
        import json

        try:
            data = json.loads((_voice_dir() / "manifest.json").read_text(encoding="utf-8"))
            _voice_manifest = data.get("phrases", {}) if isinstance(data, dict) else {}
        except (OSError, ValueError):
            _voice_manifest = {}
    return _voice_manifest


def voice_path(phrase_id: str, text: str):
    import os

    if str(os.getenv("JARVIS_ONBOARDING_VOICE", "1")).strip() == "0":
        return None
    entry = voice_manifest().get(phrase_id) or {}
    if entry.get("text") != text:
        return None
    path = _voice_dir() / str(entry.get("file") or "")
    return path if path.is_file() else None


def speak(phrase_id: str, text: str) -> bool:
    path = voice_path(phrase_id, text)
    if path is None:
        return False
    try:
        import winsound

        winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        return True
    except Exception:
        return False


def stop_voice() -> None:
    try:
        import winsound

        winsound.PlaySound(None, winsound.SND_PURGE)
    except Exception:
        pass


def tour_phrase_id(index: int) -> str:
    return f"tour_{index + 1:02d}"

DIALOG_STYLE = """
QDialog#activationDialog { background:#07090d; }
* { font-family:'Segoe UI'; }
QLabel { background:transparent; border:none; padding:0px; margin:0px; min-height:0px; max-height:16777215px; }
QFrame#activationPanel { background:#0d141c; border:1px solid rgba(0,170,255,90); border-radius:16px; }
QLabel { color:#e8f6ff; font-size:14px; }
QLabel#activationTitle { color:#00aaff; font-size:20px; font-weight:700; letter-spacing:1px; }
QLabel#activationHint { color:#8fa6b5; font-size:12px; }
QLabel#activationStatus { color:#ffcf66; font-size:13px; }
QLineEdit { background:#07090d; color:#ffffff; border:1px solid rgba(0,170,255,110); border-radius:10px; padding:10px; font-size:15px; }
QPushButton { background:qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #0a86c8, stop:1 #0068a3); color:#ffffff; border:1px solid rgba(0,170,255,160); border-radius:10px; padding:11px 18px; font-size:14px; font-weight:600; }
QPushButton:hover { background:qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #1497dc, stop:1 #0077b8); border-color:#00aaff; }
QPushButton:pressed { background:#005a8c; }
QPushButton:disabled { background:#1b3444; color:#7894a6; border-color:rgba(0,170,255,50); }
QPushButton#secondary:hover { color:#ffffff; border-color:rgba(232,246,255,140); }
QPushButton#link { background:transparent; border:none; color:#5cc8ff; padding:2px 0px; font-weight:400; font-size:12px; text-align:left; }
QPushButton#link:hover { color:#ffffff; }
QPushButton#secondary { background:transparent; color:#8fa6b5; border:1px solid rgba(143,166,181,80); font-weight:400; }
QCheckBox { color:#e8f6ff; font-size:14px; }
"""


class _Call(QObject):
    """Run one blocking HTTP call off the UI thread and deliver the result."""

    done = Signal(object, object)  # (data, error message)

    def start(self, method: str, path: str, payload: dict | None = None, timeout: float = 20.0) -> None:
        def worker():
            try:
                response = requests.request(method, f"{API_ROOT}{path}", json=payload, timeout=timeout)
                body = response.json() if response.content else {}
                if response.ok:
                    self.done.emit(body, None)
                    return
                detail = body.get("detail") if isinstance(body, dict) else None
                if isinstance(detail, dict):
                    detail = detail.get("message")
                self.done.emit(None, str(detail or f"Ошибка {response.status_code}"))
            except Exception:
                self.done.emit(None, "Jarvis ещё запускается или недоступен. Попробуйте через несколько секунд.")

        threading.Thread(target=worker, name="jarvis-activation-call", daemon=True).start()


class ActivationDialog(QDialog):
    """Mandatory sign-in + key activation shown on the first start."""

    def __init__(self, state: dict, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("activationDialog")
        self.setWindowTitle("Активация Jarvis Assist")
        self.setModal(True)
        self.setMinimumWidth(520)
        self.setStyleSheet(DIALOG_STYLE)
        self.result_state: dict = dict(state or {})
        self._calls: list[_Call] = []
        self._poll = QTimer(self)
        self._poll.setInterval(1000)
        self._poll.timeout.connect(self._poll_login)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)
        panel = QFrame()
        panel.setObjectName("activationPanel")
        outer.addWidget(panel)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(26, 24, 26, 22)
        layout.setSpacing(14)

        title = QLabel("JARVIS ASSIST")
        title.setObjectName("activationTitle")
        layout.addWidget(title)
        self.step_label = QLabel()
        self.step_label.setObjectName("activationHint")
        layout.addWidget(self.step_label)

        self.pages = QStackedWidget()
        layout.addWidget(self.pages)
        self.pages.addWidget(self._login_page())
        self.pages.addWidget(self._key_page())
        self.pages.addWidget(self._setup_page())

        self.status = QLabel()
        self.status.setObjectName("activationStatus")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        footer = QHBoxLayout()
        buy = QPushButton("Купить Jarvis")
        buy.setObjectName("secondary")
        buy.clicked.connect(lambda: webbrowser.open(SITE_URL))
        self.quit_button = QPushButton("Закрыть Jarvis")
        self.quit_button.setObjectName("secondary")
        self.quit_button.clicked.connect(self.reject)
        footer.addWidget(buy)
        footer.addStretch()
        footer.addWidget(self.quit_button)
        layout.addLayout(footer)

        login = (state or {}).get("login") or {}
        self._show_page(1 if login.get("status") == "signed_in" else 0)

    # -- pages ---------------------------------------------------------
    def _login_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        text = QLabel(
            "Добро пожаловать! Чтобы активировать Jarvis, войдите в личный кабинет "
            "jarvis-assist.pro: через Google или Telegram (откроется браузер) "
            "или по почте и паролю от кабинета."
        )
        text.setWordWrap(True)
        layout.addWidget(text)
        self.google_button = QPushButton("Войти через Google")
        self.telegram_button = QPushButton("Войти через Telegram")
        self.google_button.clicked.connect(lambda: self._login("google"))
        self.telegram_button.clicked.connect(lambda: self._login("telegram"))
        layout.addWidget(self.google_button)
        layout.addWidget(self.telegram_button)
        divider = QLabel("или по почте и паролю")
        divider.setObjectName("activationHint")
        divider.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(divider)
        self.email_edit = QLineEdit()
        self.email_edit.setPlaceholderText("Почта")
        self.password_edit = QLineEdit()
        self.password_edit.setPlaceholderText("Пароль")
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.email_edit.returnPressed.connect(self.password_edit.setFocus)
        self.password_edit.returnPressed.connect(self._login_password)
        layout.addWidget(self.email_edit)
        layout.addWidget(self.password_edit)
        self.password_button = QPushButton("Войти по почте")
        self.password_button.clicked.connect(self._login_password)
        layout.addWidget(self.password_button)
        links = QHBoxLayout()
        forgot = QPushButton("Забыли пароль?")
        register = QPushButton("Регистрация")
        for link in (forgot, register):
            link.setObjectName("link")
            link.setCursor(Qt.CursorShape.PointingHandCursor)
            link.clicked.connect(lambda: webbrowser.open(f"{SITE_URL}/cabinet"))
            links.addWidget(link)
        links.addStretch()
        layout.addLayout(links)
        return page

    def _key_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        text = QLabel("Введите ключ активации из письма после покупки. Ключ работает только для вашей копии Jarvis.")
        text.setWordWrap(True)
        layout.addWidget(text)
        self.key_edit = QLineEdit()
        self.key_edit.setPlaceholderText("JRV-XXXX-XXXX-XXXX-XXXX")
        self.key_edit.returnPressed.connect(self._activate)
        layout.addWidget(self.key_edit)
        self.activate_button = QPushButton("Активировать")
        self.activate_button.clicked.connect(self._activate)
        layout.addWidget(self.activate_button)
        return page

    def _setup_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        self.done_label = QLabel()
        self.done_label.setWordWrap(True)
        layout.addWidget(self.done_label)
        self.autostart_box = QCheckBox("Запускать Jarvis вместе с Windows")
        try:
            import autostart

            self.autostart_box.setChecked(True)  # recommended default
            self.autostart_box.setEnabled(autostart.is_supported())
        except Exception:
            self.autostart_box.setEnabled(False)
        layout.addWidget(self.autostart_box)
        tip = QLabel("Проверьте, что микрофон подключён. Дальше я покажу главные кнопки — это займёт минуту.")
        tip.setObjectName("activationHint")
        tip.setWordWrap(True)
        layout.addWidget(tip)
        start = QPushButton("Начать знакомство")
        start.clicked.connect(self._finish)
        layout.addWidget(start)
        return page

    def _show_page(self, index: int) -> None:
        self.pages.setCurrentIndex(index)
        self.step_label.setText(("Шаг 1 из 3 · Вход", "Шаг 2 из 3 · Ключ", "Шаг 3 из 3 · Готово")[index])
        self.status.clear()
        if index == 1:
            self.key_edit.setFocus()
        if index in (0, 1):
            phrase = ("activation_login", "activation_key")[index]
            speak(phrase, ACTIVATION_PHRASES[phrase])
        else:
            phrase = "activation_done_pro" if self.result_state.get("edition") == "pro" else "activation_done_lite"
            speak(phrase, ACTIVATION_PHRASES[phrase])

    # -- actions -------------------------------------------------------
    def _call(self, method, path, payload, on_done, timeout=20.0):
        call = _Call(self)
        self._calls.append(call)
        call.done.connect(on_done)
        call.start(method, path, payload, timeout)

    def _set_busy(self, busy: bool) -> None:
        for button in (self.google_button, self.telegram_button, self.password_button, self.activate_button):
            button.setEnabled(not busy)

    def _login_password(self) -> None:
        email = self.email_edit.text().strip()
        password = self.password_edit.text()
        if "@" not in email or not password:
            self.status.setText("Введите почту и пароль от личного кабинета.")
            return
        self._set_busy(True)
        self.status.setText("Вхожу…")

        def signed_in(data, error):
            self._set_busy(False)
            self.password_edit.clear()  # never keep the password in the UI
            if error:
                self.status.setText(error)
                return
            self._show_page(1)
            self.status.setText((data or {}).get("message") or "Вы вошли.")

        self._call("POST", "/api/account/login/password", {"email": email, "password": password}, signed_in)

    def _login(self, provider: str) -> None:
        self._set_busy(True)
        self.status.setText("Открываю браузер…")

        def started(data, error):
            if error:
                self._set_busy(False)
                self.status.setText(error)
                return
            self.status.setText((data or {}).get("message") or "Завершите вход в браузере.")
            self._poll.start()

        self._call("POST", "/api/account/login", {"provider": provider}, started)

    def _poll_login(self) -> None:
        def polled(data, error):
            if error:
                return
            status = (data or {}).get("status")
            if status == "waiting":
                return
            self._poll.stop()
            self._set_busy(False)
            if status == "signed_in":
                self._show_page(1)
                self.status.setText((data or {}).get("message") or "Вы вошли.")
            else:
                self.status.setText((data or {}).get("message") or "Вход не выполнен. Попробуйте ещё раз.")

        self._call("GET", "/api/account/login", None, polled, timeout=5.0)

    def _activate(self) -> None:
        key = self.key_edit.text().strip()
        if not key:
            self.status.setText("Введите ключ из письма.")
            return
        self._set_busy(True)
        self.status.setText("Проверяю ключ…")

        def activated(data, error):
            self._set_busy(False)
            if error:
                self.status.setText(error)
                return
            self.result_state = dict(data or {})
            edition.set_state(self.result_state)
            label = self.result_state.get("edition_label") or ""
            self.done_label.setText(f"Jarvis {label} активирован на этом компьютере. Спасибо за покупку!")
            self._show_page(2)

        self._call("POST", "/api/edition/activate", {"key": key}, activated, timeout=30.0)

    def _finish(self) -> None:
        if self.autostart_box.isEnabled():
            try:
                import autostart

                autostart.set_enabled(self.autostart_box.isChecked())
            except Exception:
                pass
        self.accept()

    def reject(self) -> None:  # noqa: D401 - Qt override
        self._poll.stop()
        super().reject()


# ---------------------------------------------------------------------------
# PRO locks on an already-built window
# ---------------------------------------------------------------------------


def install_locks(window) -> None:
    """Attach Lite locks to the built window (no-op in PRO)."""
    if edition.allows("dictation"):
        return
    composer = getattr(window, "composer", None)
    original = getattr(window, "toggle_voice_from_composer", None)
    if composer is None or original is None or getattr(window, "_edition_dictation_locked", False):
        return

    def locked_dictation():
        message = edition.pro_text("dictation")
        for name in ("show_chat_notice", "show_status_message"):
            notify = getattr(window, name, None)
            if callable(notify):
                try:
                    notify(message)
                    return
                except Exception:
                    pass
        try:
            from PySide6.QtWidgets import QToolTip
            from PySide6.QtGui import QCursor

            QToolTip.showText(QCursor.pos(), message, composer)
        except Exception:
            pass

    try:
        composer.voice_requested.disconnect(original)
    except Exception:
        pass
    composer.voice_requested.connect(locked_dictation)
    window._edition_dictation_locked = True


# ---------------------------------------------------------------------------
# Guided tour
# ---------------------------------------------------------------------------


TOUR_STEPS = (
    # (target, menu item text or None, spoken/on-screen text, wait for a click)
    # target: window attribute, "hud:<NAME>" (HUD ring command) or
    # "tech:<NAME>" (side TECH-A icon); None = message without a target.
    ("jarvis_button", None,
     "Это главная кнопка. Нажмите START, и я начну слушать. Дальше просто "
     "скажите «Джарвис» и команду, например: «Джарвис, открой браузер».", True),
    ("hud:CHAT", None,
     "Сверху на кольце — главные разделы. Нажмите CHAT, чтобы открыть текстовый чат.", True),
    ("composer", None,
     "Здесь пишете сообщение и нажимаете Enter. Можно прикрепить файл или картинку.", False),
    ("chat_model_combo", None,
     "Здесь видно, какая модель отвечает. Локальная модель работает без интернета, "
     "всё остаётся на вашем компьютере.", False),
    ("pinned_chats_list", None,
     "Слева — закреплённые и последние чаты. Важный чат можно закрепить, чтобы он всегда был под рукой.", False),
    ("assistant_toggle", None,
     "Переключатель «Ассистент» включает и выключает голосового помощника.", False),
    ("microphone_toggle", None,
     "«Микрофон» быстро выключает прослушивание, например на время звонка.", False),
    ("menu", "АССИСТЕНТ",
     "Теперь нажмите «АССИСТЕНТ», чтобы вернуться к кольцу Джарвиса.", True),
    ("hud:AGENTS", None,
     "AGENTS — мои помощники: планировщик, исполнитель и критик. Опасные действия "
     "я всегда сначала подтверждаю у вас.", False),
    ("hud:FUNCTION", None,
     "FUNCTION — список всего, что я умею: команды Windows, приложения, игры и виджеты.", False),
    ("hud:HISTORY", None,
     "HISTORY — история всех ваших чатов.", False),
    ("tech:GAME", None,
     "Кнопки по бокам кольца — быстрые действия. GAME включает игровой режим "
     "с подсказками тренера и мониторингом нагрузки.", False),
    ("hud:PROV", None,
     "Внизу кольца: провайдер и модель, режим виджета и настройки.", False),
    ("hud:VID", None,
     "Эта кнопка сворачивает меня в компактное кольцо поверх рабочего стола и разворачивает обратно.", False),
    ("hud:SET", None,
     "И последнее: нажмите SET. В настройках — микрофон, голос, автозапуск и ваша лицензия.", True),
    (None, None,
     "Готово! Скажите «Джарвис, который час?», и я отвечу. Если что-то не работает, "
     "загляните в раздел FAQ на сайте jarvis-assist.pro.", False),
)

ROUND_TARGETS = {"jarvis_button"}
RING_PAD = 8
RING_BAND = 6


class TourOverlay(QWidget):
    """Highlight one control with a glowing ring and explain it.

    Nothing is dimmed: the main window is often translucent over the
    desktop, so a dark veil would paint a grey box over the wallpaper.  The
    overlay's mask covers only the ring band and the hint bubble, so every
    real control (including the highlighted one) stays clickable.
    """

    finished = Signal()

    def __init__(self, window, steps=TOUR_STEPS) -> None:
        super().__init__(window)
        self.window_ref = window
        self.steps = list(steps)
        self.index = -1
        self.hole = QRect()
        self.round_hole = False
        self._watched = None
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self.bubble = QFrame(self)
        self.bubble.setObjectName("tourBubble")
        # Explicit label metrics: the main window stylesheet must not leak
        # fixed heights/paddings into the hint (that clipped the text).
        self.bubble.setStyleSheet(
            "QFrame#tourBubble{background:#0d141c;border:1px solid #00aaff;border-radius:14px;}"
            "QLabel{color:#e8f6ff;font-family:'Segoe UI';font-size:14px;background:transparent;border:none;"
            "padding:0px;margin:0px;min-height:0px;max-height:16777215px;}"
            "QLabel#tourStep{color:#00aaff;font-size:11px;font-weight:700;letter-spacing:1px;}"
            "QPushButton{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #0a86c8,stop:1 #0068a3);color:#ffffff;"
            "border:1px solid rgba(0,170,255,160);border-radius:9px;padding:7px 14px;font-family:'Segoe UI';"
            "font-size:13px;font-weight:600;min-height:0px;}"
            "QPushButton:hover{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #1497dc,stop:1 #0077b8);border-color:#00aaff;}"
            "QPushButton#tourSkip{background:transparent;color:#8fa6b5;border:none;font-weight:400;}"
            "QPushButton#tourSkip:hover{color:#ffffff;}"
        )
        self.bubble_width = 360
        self.bubble.setFixedWidth(self.bubble_width)
        layout = QVBoxLayout(self.bubble)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(8)
        self.step_label = QLabel()
        self.step_label.setObjectName("tourStep")
        self.text_label = QLabel()
        self.text_label.setWordWrap(True)
        self.text_label.setTextFormat(Qt.TextFormat.PlainText)
        self.text_label.setFixedWidth(self.bubble_width - 36)
        layout.addWidget(self.step_label)
        layout.addWidget(self.text_label)
        buttons = QHBoxLayout()
        self.skip_button = QPushButton("Пропустить")
        self.skip_button.setObjectName("tourSkip")
        self.skip_button.clicked.connect(self.finish)
        self.next_button = QPushButton("Далее")
        self.next_button.clicked.connect(self.next_step)
        buttons.addWidget(self.skip_button)
        buttons.addStretch()
        buttons.addWidget(self.next_button)
        layout.addLayout(buttons)
        window.installEventFilter(self)

    # -- targets -------------------------------------------------------
    def _widget(self, target):
        if not target:
            return None
        if target.startswith("hud:"):
            return (getattr(self.window_ref, "hud_panel_button_map", {}) or {}).get(target[4:])
        if target.startswith("tech:"):
            name = target[5:]
            for widget in self.window_ref.findChildren(QWidget, "techTool"):
                if widget.toolTip() == name:
                    return widget
            return None
        return getattr(self.window_ref, target, None)

    @staticmethod
    def _shown(widget) -> bool:
        return (widget is not None and callable(getattr(widget, "isVisible", None))
                and widget.isVisible() and widget.width() > 0 and widget.height() > 0)

    def _target_rect(self, step) -> QRect | None:
        target, item_text, _text, _wait = step
        if target is None:
            return QRect()
        widget = self._widget(target)
        if not self._shown(widget):
            return None
        rect = widget.rect()
        if item_text is not None:
            items = widget.findItems(item_text, Qt.MatchFlag.MatchExactly) if hasattr(widget, "findItems") else []
            if not items:
                return None
            rect = widget.visualItemRect(items[0])
            origin = widget.viewport().mapTo(self.window_ref, rect.topLeft())
        else:
            origin = widget.mapTo(self.window_ref, QPoint(0, 0))
        result = QRect(origin, rect.size())
        if widget.objectName() == "hudPanelIcon":
            # lower HUD icons have a forgiving 84x68 hitbox that overlaps the
            # neighbours; ring only the visible icon cell
            result = QRect(0, 0, 54, 48)
            result.moveCenter(QRect(origin, rect.size()).center())
        if not self.window_ref.rect().intersects(result):
            return None
        return result.adjusted(-RING_PAD, -RING_PAD, RING_PAD, RING_PAD)

    def _watch(self, step) -> None:
        self._unwatch()
        target, item_text, _text, wait = step
        if not wait or target is None:
            return
        if target.startswith("hud:"):
            # HUD clicks are routed by an application-level hit tester that
            # consumes the mouse event, so watch the action itself instead.
            name = target[4:]
            original = self.window_ref.handle_hud_panel_action

            def watched_action(action, source_key=None, _original=original):
                result = _original(action, source_key)
                if (source_key or action) == name:
                    self._unwatch()
                    QTimer.singleShot(450, self.next_step)
                return result

            self.window_ref.handle_hud_panel_action = watched_action
            self._hud_patched = True
            return
        widget = self._widget(target)
        watched = widget.viewport() if item_text is not None and hasattr(widget, "viewport") else widget
        if watched is not None:
            watched.installEventFilter(self)
            self._watched = watched

    def _unwatch(self) -> None:
        if getattr(self, "_hud_patched", False):
            try:
                del self.window_ref.handle_hud_panel_action  # back to the class method
            except AttributeError:
                pass
            self._hud_patched = False
        if self._watched is not None:
            try:
                self._watched.removeEventFilter(self)
            except Exception:
                pass
        self._watched = None

    def eventFilter(self, obj, event):  # noqa: N802 - Qt override
        if obj is self.window_ref and event.type() in (QEvent.Type.Resize, QEvent.Type.Move, QEvent.Type.LayoutRequest):
            QTimer.singleShot(0, self._layout)
        elif obj is self._watched and event.type() == QEvent.Type.MouseButtonRelease:
            step = self.steps[self.index]
            if step[1] is None or self.hole.contains(obj.mapTo(self.window_ref, event.position().toPoint())):
                self._unwatch()
                # let the click open its page first, then point at the next control
                QTimer.singleShot(450, self.next_step)
        return False

    # -- steps ---------------------------------------------------------
    def start(self) -> None:
        self.setGeometry(self.window_ref.rect())
        self.show()
        self.raise_()
        self.next_step()

    def next_step(self) -> None:
        self.index += 1
        while self.index < len(self.steps):
            if self._target_rect(self.steps[self.index]) is not None:
                break
            self.index += 1  # control not shown in this layout: skip it
        if self.index >= len(self.steps):
            self.finish()
            return
        step = self.steps[self.index]
        self.round_hole = step[0] in ROUND_TARGETS
        self.step_label.setText(f"ЗНАКОМСТВО · {self.index + 1} ИЗ {len(self.steps)}")
        self.text_label.setText(step[2])
        stop_voice()
        speak(tour_phrase_id(self.index), step[2])
        waiting = step[3]
        self.next_button.setVisible(not waiting)
        self.next_button.setText("Готово" if self.index == len(self.steps) - 1 else "Далее")
        self._watch(step)
        self._layout()
        self.raise_()

    def _fit_bubble(self) -> None:
        text_height = self.text_label.heightForWidth(self.text_label.width())
        self.text_label.setFixedHeight(max(text_height, self.text_label.fontMetrics().lineSpacing()))
        self.bubble.layout().activate()
        self.bubble.setFixedHeight(self.bubble.layout().sizeHint().height())

    def _layout(self) -> None:
        if self.index < 0 or self.index >= len(self.steps):
            return
        self.setGeometry(self.window_ref.rect())
        rect = self._target_rect(self.steps[self.index])
        self.hole = rect or QRect()
        self._fit_bubble()
        bubble = self.bubble.size()
        width, height = self.width(), self.height()
        if self.hole.isEmpty():
            pos = QPoint((width - bubble.width()) // 2, (height - bubble.height()) // 2)
        else:
            candidates = (
                QPoint(self.hole.right() + 16, self.hole.center().y() - bubble.height() // 2),
                QPoint(self.hole.left() - bubble.width() - 16, self.hole.center().y() - bubble.height() // 2),
                QPoint(self.hole.center().x() - bubble.width() // 2, self.hole.bottom() + 16),
                QPoint(self.hole.center().x() - bubble.width() // 2, self.hole.top() - bubble.height() - 16),
            )
            pos = None
            for candidate in candidates:
                box = QRect(candidate, bubble)
                if self.rect().contains(box) and not box.intersects(self.hole):
                    pos = candidate
                    break
            if pos is None:
                pos = candidates[0]
            pos = QPoint(max(8, min(pos.x(), width - bubble.width() - 8)),
                         max(8, min(pos.y(), height - bubble.height() - 8)))
        self.bubble.move(pos)
        region = QRegion(self.bubble.geometry())
        if not self.hole.isEmpty():
            kind = QRegion.RegionType.Ellipse if self.round_hole else QRegion.RegionType.Rectangle
            outer = self.hole.adjusted(-RING_BAND, -RING_BAND, RING_BAND, RING_BAND)
            band = QRegion(outer, kind).subtracted(QRegion(self.hole.adjusted(2, 2, -2, -2), kind))
            region = region.united(band)
        self.setMask(region)  # everything else stays clickable
        self.bubble.raise_()
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt override
        if self.hole.isEmpty():
            return
        from PySide6.QtGui import QPen

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        ring = self.hole.adjusted(-2, -2, 2, 2)
        for pen_width, alpha in ((9, 50), (5, 110), (2, 255)):
            painter.setPen(QPen(QColor(0, 170, 255, alpha), pen_width))
            if self.round_hole:
                painter.drawEllipse(ring)
            else:
                painter.drawRoundedRect(ring, 12, 12)

    def finish(self) -> None:
        self._unwatch()
        if self.index < len(self.steps) - 1:
            stop_voice()  # skipped early: do not keep talking
        try:
            self.window_ref.removeEventFilter(self)
        except Exception:
            pass
        self.hide()
        self.finished.emit()
        self.deleteLater()


def start_tour(window, settings=None, force: bool = False) -> TourOverlay | None:
    version = edition.version() or "1"
    if settings is not None and not force and str(settings.value(TOUR_SETTINGS_KEY, "") or ""):
        return None
    overlay = TourOverlay(window)
    window._onboarding_active = True
    overlay.finished.connect(lambda: setattr(window, "_onboarding_active", False))
    if settings is not None:
        overlay.finished.connect(lambda: settings.setValue(TOUR_SETTINGS_KEY, version))
    window._guided_tour = overlay
    overlay.start()
    return overlay


# ---------------------------------------------------------------------------
# Entry point used by jarvis_ui.main()
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# One account window: the jarvis-assist.pro cabinet session + this PC's license
# ---------------------------------------------------------------------------

PROVIDER_LABELS = {"google": "Google", "telegram": "Telegram", "password": "почта и пароль", "email": "почта и пароль"}


class CabinetLoginDialog(ActivationDialog):
    """Only the sign-in page of the activation dialog (no key step)."""

    def __init__(self, state: dict, parent=None) -> None:
        super().__init__(dict(state or {}, login={"status": "idle"}), parent)
        self.setWindowTitle("Вход в личный кабинет")

    def _show_page(self, index: int) -> None:
        if index >= 1:  # signed in: nothing else to do here
            self.accept()
            return
        super()._show_page(index)
        self.step_label.setText("Вход в личный кабинет jarvis-assist.pro")
        self.quit_button.setText("Закрыть")


def sync_profile_from_account(settings, state: dict) -> bool:
    """Fill empty local profile fields from the signed-in cabinet account.

    Only empty fields are filled (the user's own edits win).  A masked
    e-mail (``d***@gmail.com``) is never written.  Returns True if changed.
    """
    if settings is None:
        return False
    login = (state or {}).get("login") or {}
    if login.get("status") != "signed_in":
        return False
    account = login.get("account") or {}
    email = str(account.get("email") or "").strip()
    name = str(account.get("name") or "").strip()
    changed = False
    for key, value in (("profile_email", email if "@" in email and "*" not in email else ""),
                       ("profile_display_name", name), ("profile_address", name)):
        if value and not str(settings.value(key, "") or "").strip():
            settings.setValue(key, value)
            changed = True
    if changed and hasattr(settings, "sync"):
        settings.sync()
    return changed


def account_summary(state: dict) -> dict:
    """Plain-text lines of the account window, derived from /api/edition."""
    state = dict(state or {})
    login = state.get("login") or {}
    account = login.get("account") or {}
    signed_in = login.get("status") == "signed_in"
    name = account.get("name") or account.get("email") or state.get("licensee") or ""
    provider = PROVIDER_LABELS.get(str(account.get("provider") or login.get("provider") or "").lower(), "")
    email = str(account.get("email") or "")
    if signed_in:
        who = name or email or "вход выполнен"
        if name and email:
            who = f"{name}, {email}"
        account_line = f"Аккаунт: {who}" + (f" (вход: {provider})" if provider else "")
    else:
        account_line = "Аккаунт: вход не выполнен"
    label = state.get("edition_label") or "Lite"
    if state.get("source") == "license" and state.get("activated"):
        license_line = f"Лицензия: Jarvis {label}, активирована на этом компьютере"
    elif state.get("source") == "developer":
        license_line = f"Лицензия: режим разработчика (Jarvis {label})"
    else:
        license_line = "Лицензия: не активирована"
    version = state.get("version") or ""
    return {"signed_in": signed_in, "account": account_line, "license": license_line,
            "version": f"Версия: {version}" if version else "", "message": state.get("message") or ""}


class CabinetAccountDialog(QDialog):
    """Account window backed by the same session as activation."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("activationDialog")
        self.setWindowTitle("Аккаунт Jarvis")
        self.setMinimumWidth(480)
        self.setStyleSheet(DIALOG_STYLE)
        self._calls: list[_Call] = []
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)
        panel = QFrame()
        panel.setObjectName("activationPanel")
        outer.addWidget(panel)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(26, 24, 26, 22)
        layout.setSpacing(12)
        title = QLabel("АККАУНТ JARVIS")
        title.setObjectName("activationTitle")
        layout.addWidget(title)
        self.info = QLabel()
        self.info.setWordWrap(True)
        layout.addWidget(self.info)
        self.status = QLabel()
        self.status.setObjectName("activationStatus")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.cabinet_button = QPushButton("Открыть личный кабинет")
        self.cabinet_button.clicked.connect(lambda: webbrowser.open(f"{SITE_URL}/cabinet"))
        self.login_button = QPushButton("Войти в аккаунт")
        self.login_button.clicked.connect(self._login)
        self.logout_button = QPushButton("Выйти из аккаунта")
        self.logout_button.setObjectName("secondary")
        self.logout_button.clicked.connect(self._logout)
        close = QPushButton("Закрыть")
        close.setObjectName("secondary")
        close.clicked.connect(self.accept)
        for button in (self.cabinet_button, self.login_button, self.logout_button, close):
            layout.addWidget(button)
        self.refresh(edition.fetch_state() or edition.state())

    def refresh(self, state: dict) -> None:
        self.state_data = dict(state or {})
        parent = self.parent()
        if sync_profile_from_account(getattr(parent, "ui_settings", None), self.state_data):
            refresh_card = getattr(parent, "_refresh_user_profile_card", None)
            if callable(refresh_card):
                refresh_card()
        summary = account_summary(self.state_data)
        self.info.setText("\n".join(line for line in (summary["account"], summary["license"], summary["version"]) if line))
        self.login_button.setVisible(not summary["signed_in"])
        self.logout_button.setVisible(summary["signed_in"])
        self.status.setText("" if summary["signed_in"] else
                            "Войдите тем же способом, что и на сайте: Google, Telegram или почта и пароль.")

    def _login(self) -> None:
        dialog = CabinetLoginDialog(self.state_data, self)
        dialog.exec()
        self.refresh(edition.fetch_state() or self.state_data)

    def _logout(self) -> None:
        call = _Call(self)
        self._calls.append(call)

        def done(data, error):
            if error:
                self.status.setText(error)
                return
            edition.set_state(data or {})
            self.refresh(data or {})
            self.status.setText("Вы вышли из аккаунта. Активация Jarvis на этом компьютере сохранена.")

        call.done.connect(done)
        call.start("POST", "/api/account/logout", None, 15.0)


WHATS_NEW_SETTINGS_KEY = "onboarding/whats_new_version"


def show_whats_new(parent=None) -> None:
    try:
        data = requests.get(f"{API_ROOT}/api/version", timeout=3).json()
    except Exception:
        data = {}
    dialog = QDialog(parent)
    dialog.setObjectName("activationDialog")
    dialog.setStyleSheet(DIALOG_STYLE)
    dialog.setWindowTitle("Что нового в Jarvis")
    dialog.setMinimumWidth(460)
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(24, 22, 24, 20)
    title = QLabel(f"JARVIS ASSIST {data.get('version') or edition.version()}")
    title.setObjectName("activationTitle")
    layout.addWidget(title)
    for entry in data.get("release_notes") or []:
        head = QLabel(f"{entry.get('version', '')} · {entry.get('title', '')}")
        head.setObjectName("activationHint")
        layout.addWidget(head)
        body = QLabel("\n".join(f"• {item}" for item in entry.get("items") or []))
        body.setWordWrap(True)
        layout.addWidget(body)
    close = QPushButton("Понятно")
    close.clicked.connect(dialog.accept)
    layout.addWidget(close)
    dialog.exec()


def attach_tray(window, tray, settings=None) -> None:
    """Version in the tray tooltip plus "What's new" and "Tour" entries."""
    if tray is None or getattr(tray, "menu", None) is None:
        return
    label = " · ".join(part for part in (edition.version(), edition.edition_label()) if part)
    try:
        tray.tray_icon.setToolTip(f"Jarvis Assistant {label}".strip())
    except Exception:
        pass
    from PySide6.QtGui import QAction

    first = tray.menu.actions()[0] if tray.menu.actions() else None
    news = QAction(f"Что нового{(' в ' + edition.version()) if edition.version() else ''}", tray.menu)
    news.triggered.connect(lambda: show_whats_new(window))
    tour = QAction("Знакомство с Jarvis", tray.menu)
    tour.triggered.connect(lambda: (tray.show_window() if hasattr(tray, "show_window") else None,
                                    start_tour(window, settings, force=True)))
    tray.menu.insertAction(first, news)
    tray.menu.insertAction(first, tour)
    tray.menu.insertSeparator(first)


def run_first_start(window, settings=None, tray=None) -> bool:
    """Activation gate + locks + tour.  Returns False when the user quits."""
    import sys

    state = edition.fetch_state()
    activated_now = False
    tour_pending = "--tour" in sys.argv or (
        state.get("source") == "license" and settings is not None
        and not str(settings.value(TOUR_SETTINGS_KEY, "") or ""))
    if (state and not state.get("activated", True)) or tour_pending:
        # silence the startup phrase: activation/tour voice would be cut off
        window._onboarding_active = True
    if state and not state.get("activated", True):
        dialog = ActivationDialog(state, window)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return False
        state = edition.fetch_state() or dialog.result_state
        activated_now = True
    install_locks(window)
    attach_tray(window, tray, settings)
    if sync_profile_from_account(settings, state) and hasattr(window, "_refresh_user_profile_card"):
        try:
            window._refresh_user_profile_card()
        except Exception:
            pass
    version = edition.version()
    if activated_now or "--tour" in sys.argv:
        QTimer.singleShot(400, lambda: start_tour(window, settings, force=True))
        if settings is not None and version:
            settings.setValue(WHATS_NEW_SETTINGS_KEY, version)
    elif state.get("source") == "license":
        if tour_pending:
            # never toured yet: the tour comes first; "What's new" is implied
            if settings is not None and version:
                settings.setValue(WHATS_NEW_SETTINGS_KEY, version)
            QTimer.singleShot(1200, lambda: start_tour(window, settings))
        elif settings is not None and version and str(settings.value(WHATS_NEW_SETTINGS_KEY, "") or "") != version:
            settings.setValue(WHATS_NEW_SETTINGS_KEY, version)
            QTimer.singleShot(1500, lambda: show_whats_new(window))
    return True
