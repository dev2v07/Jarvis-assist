"""Desktop widgets: a registry of every Jarvis widget that can live on the desktop.

Existing widgets keep their own implementation and persistence (weather card
and the floating voice-status window) but share the card style from
``features.desktop_card_style``.  Cards defined here: clock, system monitor,
focus timer, network speed, calendar and a sticky note.
``DesktopWidgetManager`` gives Settings → «Виджеты» one uniform API:
``is_visible(key)``, ``show(key, at=None)``, ``hide(key)``.
"""

from __future__ import annotations

import json
import time
from datetime import datetime

from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QMenu, QVBoxLayout, QWidget

from features import desktop_card_style as card_style

try:
    import psutil
except Exception:  # pragma: no cover - optional
    psutil = None


MONTHS_RU = (
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
)
MONTHS_NOMINATIVE_RU = (
    "январь", "февраль", "март", "апрель", "май", "июнь",
    "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь",
)
WEEKDAYS_RU = ("понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье")


class _GlassDesktopCard(QWidget):
    """Frameless draggable Jarvis card: accent header + body, right-click menu.

    Every desktop widget uses ``features.desktop_card_style`` so they look
    like one family (same glass, border, radius, header and fonts).
    """

    key = ""
    title = ""
    header = ""
    interval_ms = 1000
    card_size = (card_style.WIDTH, 110)

    def __init__(self, manager):
        super().__init__(None)
        self.manager = manager
        self._drag_offset = None
        self._press_pos = None
        self.setWindowTitle(f"Jarvis — {self.title}")
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(*self.card_size)
        self.card = QFrame(self)
        self.card.setObjectName("jarvisDesktopCard")
        self.card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.head = QLabel((self.header or self.title).upper(), self.card)
        self.label = QLabel(self.card)
        self.label.setTextFormat(Qt.TextFormat.RichText)
        self.label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.label.setWordWrap(True)
        for child in (self.head, self.label):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        inner = QVBoxLayout(self.card)
        inner.setContentsMargins(14, 10, 14, 12)
        inner.setSpacing(4)
        inner.addWidget(self.head)
        inner.addWidget(self.label, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.card)
        self.refresh_style()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.refresh()

    def accent(self) -> str:
        return self.manager.accent()

    def refresh_style(self):
        accent = self.accent()
        self.card.setStyleSheet(card_style.card_frame_stylesheet("QFrame#jarvisDesktopCard", accent))
        self.head.setStyleSheet(card_style.header_stylesheet(accent))
        self.label.setStyleSheet(card_style.body_stylesheet())

    def refresh(self):  # pragma: no cover - overridden
        pass

    def clicked(self):
        """Plain click (no drag) on the card."""

    def extra_menu(self, menu):
        """Subclasses add their own context actions."""

    def settings_entry(self) -> dict:
        return self.manager._settings().setdefault(self.key, {})

    def showEvent(self, event):
        self.timer.start(self.interval_ms)
        self.refresh()
        super().showEvent(event)

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.globalPosition().toPoint()
            self._drag_offset = self._press_pos - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._drag_offset is not None:
            moved = (event.globalPosition().toPoint() - (self._press_pos or QPoint())).manhattanLength()
            self._drag_offset = None
            if moved <= 4:
                self.clicked()
            else:
                self.manager.save_position(self.key, self.pos())
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        self.extra_menu(menu)
        if menu.actions():
            menu.addSeparator()
        remove = menu.addAction("Убрать с рабочего стола")
        if menu.exec(event.globalPos()) is remove:
            self.manager.hide(self.key)


def _big(value: str, accent: str, size: int = 30) -> str:
    return f"<div style='font-size:{size}px; font-weight:700; color:{accent};'>{value}</div>"


def _muted(text: str) -> str:
    return f"<div style='font-size:12px; color:{card_style.MUTED};'>{text}</div>"


class ClockDesktopWidget(_GlassDesktopCard):
    key = "clock"
    title = "часы"
    header = "Время"
    interval_ms = 1000
    card_size = (card_style.WIDTH, 110)

    def refresh(self):
        now = datetime.now()
        date = f"{WEEKDAYS_RU[now.weekday()]}, {now.day} {MONTHS_RU[now.month - 1]}"
        self.label.setText(_big(f"{now:%H:%M}", self.accent(), 34) + _muted(date))


def _bar(value: float, accent: str) -> str:
    filled = max(0, min(10, round(value / 10)))
    return (f"<span style='color:{accent};'>{'▮' * filled}</span>"
            f"<span style='color:#2b3644;'>{'▮' * (10 - filled)}</span>")


class SystemDesktopWidget(_GlassDesktopCard):
    key = "system"
    title = "монитор системы"
    header = "Система"
    interval_ms = 2000
    card_size = (card_style.WIDTH, 120)

    def refresh(self):
        accent = self.accent()
        if psutil is None:
            self.label.setText(_muted("Монитор недоступен"))
            return
        try:
            values = (
                ("CPU", psutil.cpu_percent(interval=None)),
                ("RAM", psutil.virtual_memory().percent),
                ("ДИСК C", psutil.disk_usage("C:\\").percent),
            )
        except Exception:
            self.label.setText(_muted("Нет данных"))
            return
        rows = "".join(
            f"<tr><td style='color:{card_style.MUTED}; padding-right:8px;'>{name}</td>"
            f"<td style='font-size:11px;'>{_bar(value, accent)}</td>"
            f"<td style='color:white; font-weight:700; padding-left:8px;' align='right'>{value:.0f}%</td></tr>"
            for name, value in values
        )
        self.label.setText(f"<table style='font-size:13px;'>{rows}</table>")


class FocusTimerDesktopWidget(_GlassDesktopCard):
    """Pomodoro-style focus timer: click = start/pause, menu = 5/15/25/50 min, reset."""

    key = "focus"
    title = "таймер фокуса"
    header = "Фокус"
    interval_ms = 500
    card_size = (card_style.WIDTH, 116)

    def __init__(self, manager):
        entry = manager._settings().get("focus", {}) if hasattr(manager, "_settings") else {}
        self.minutes = int(entry.get("minutes", 25) or 25)
        self.remaining = float(self.minutes * 60)
        self.running = False
        self._last = None
        super().__init__(manager)

    def refresh(self):
        if self.running and self._last is not None:
            now = time.monotonic()
            self.remaining = max(0.0, self.remaining - (now - self._last))
            self._last = now
            if self.remaining <= 0:
                self.running = False
                QApplication.beep()
        minutes, seconds = divmod(int(round(self.remaining)), 60)
        if self.remaining <= 0:
            hint = "Готово! Нажмите, чтобы начать заново"
        elif self.running:
            hint = "Идёт фокус · нажмите для паузы"
        else:
            hint = f"Нажмите, чтобы начать · {self.minutes} мин"
        self.label.setText(_big(f"{minutes:02d}:{seconds:02d}", self.accent(), 32) + _muted(hint))

    def clicked(self):
        if self.remaining <= 0:
            self.remaining = float(self.minutes * 60)
        self.running = not self.running
        self._last = time.monotonic() if self.running else None
        self.refresh()

    def set_minutes(self, minutes: int):
        self.minutes = int(minutes)
        self.running = False
        self._last = None
        self.remaining = float(self.minutes * 60)
        self.settings_entry()["minutes"] = self.minutes
        self.manager._persist()
        self.refresh()

    def extra_menu(self, menu):
        reset = menu.addAction("Сбросить")
        reset.triggered.connect(lambda: self.set_minutes(self.minutes))
        for minutes in (5, 15, 25, 50):
            action = menu.addAction(f"{minutes} минут")
            action.triggered.connect(lambda _=False, m=minutes: self.set_minutes(m))


def _speed(value: float) -> str:
    if value >= 1024 * 1024:
        return f"{value / 1024 / 1024:.1f} МБ/с"
    if value >= 1024:
        return f"{value / 1024:.0f} КБ/с"
    return f"{value:.0f} Б/с"


class NetworkDesktopWidget(_GlassDesktopCard):
    key = "network"
    title = "сеть"
    header = "Сеть"
    interval_ms = 1000
    card_size = (card_style.WIDTH, 104)

    def __init__(self, manager):
        self._previous = None
        super().__init__(manager)

    def refresh(self):
        accent = self.accent()
        if psutil is None:
            self.label.setText(_muted("Нет данных о сети"))
            return
        try:
            counters = psutil.net_io_counters()
        except Exception:
            self.label.setText(_muted("Нет данных о сети"))
            return
        now = time.monotonic()
        down = up = 0.0
        if self._previous is not None:
            elapsed = max(0.001, now - self._previous[0])
            down = (counters.bytes_recv - self._previous[1]) / elapsed
            up = (counters.bytes_sent - self._previous[2]) / elapsed
        self._previous = (now, counters.bytes_recv, counters.bytes_sent)
        self.label.setText(
            "<table style='font-size:15px;'>"
            f"<tr><td style='color:{accent}; padding-right:8px;'>▼</td><td style='color:white; font-weight:700;'>{_speed(down)}</td></tr>"
            f"<tr><td style='color:{accent}; padding-right:8px;'>▲</td><td style='color:white; font-weight:700;'>{_speed(up)}</td></tr>"
            "</table>"
        )


class CalendarDesktopWidget(_GlassDesktopCard):
    key = "calendar"
    title = "календарь"
    header = "Календарь"
    interval_ms = 60_000
    card_size = (card_style.WIDTH, 196)

    def refresh(self):
        import calendar

        accent = self.accent()
        today = datetime.now().date()
        weeks = calendar.Calendar(firstweekday=0).monthdayscalendar(today.year, today.month)
        head = "".join(f"<td align='center' style='color:{card_style.MUTED}; font-size:10px;'>{d}</td>"
                       for d in ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"))
        rows = ""
        for week in weeks:
            cells = ""
            for index, day in enumerate(week):
                if not day:
                    cells += "<td></td>"
                elif day == today.day:
                    cells += (f"<td align='center' style='background:{accent}; color:#05080c;"
                              f" font-weight:700;'>{day}</td>")
                else:
                    color = "#e38b95" if index >= 5 else "white"
                    cells += f"<td align='center' style='color:{color};'>{day}</td>"
            rows += f"<tr>{cells}</tr>"
        month = MONTHS_NOMINATIVE_RU[today.month - 1].capitalize()
        self.label.setText(
            f"<div style='font-size:13px; font-weight:700; color:white;'>{month} {today.year}</div>"
            f"<table width='100%' cellspacing='2' style='font-size:12px;'><tr>{head}</tr>{rows}</table>"
        )


class NoteDesktopWidget(_GlassDesktopCard):
    """Sticky note: click to edit, text is kept between launches."""

    key = "note"
    title = "заметка"
    header = "Заметка"
    interval_ms = 60_000
    card_size = (card_style.WIDTH, 150)

    def text(self) -> str:
        return str(self.settings_entry().get("text") or "")

    def refresh(self):
        import html

        text = self.text()
        if text:
            body = html.escape(text).replace("\n", "<br>")
            self.label.setText(f"<div style='font-size:13px; color:white;'>{body}</div>")
        else:
            self.label.setText(_muted("Нажмите, чтобы написать заметку"))

    def clicked(self):
        from PySide6.QtWidgets import QInputDialog

        text, ok = QInputDialog.getMultiLineText(self, "Заметка", "Текст заметки:", self.text())
        if ok:
            self.settings_entry()["text"] = text.strip()[:2000]
            self.manager._persist()
            self.refresh()

    def extra_menu(self, menu):
        edit = menu.addAction("Изменить")
        edit.triggered.connect(self.clicked)
        clear = menu.addAction("Очистить")

        def do_clear():
            self.settings_entry()["text"] = ""
            self.manager._persist()
            self.refresh()

        clear.triggered.connect(do_clear)


class DesktopWidgetManager:
    """Uniform show/hide/position for all desktop widgets of the main window."""

    CATALOG = (
        ("weather", "Погода", "Карточка погоды из боковой панели."),
        ("status", "Окно состояния Jarvis", "Что Jarvis слышит и отвечает в голосовом режиме."),
        ("clock", "Часы и дата", "Крупное время и дата."),
        ("system", "Монитор системы", "Загрузка процессора, памяти и диска C."),
        ("focus", "Таймер фокуса", "Помодоро: 25 минут работы. Клик — старт и пауза."),
        ("network", "Сеть", "Скорость загрузки и отдачи прямо сейчас."),
        ("calendar", "Календарь", "Текущий месяц, сегодняшний день подсвечен."),
        ("note", "Заметка", "Короткая заметка на рабочем столе. Клик — редактировать."),
    )
    NEW_WIDGETS = {
        "clock": ClockDesktopWidget,
        "system": SystemDesktopWidget,
        "focus": FocusTimerDesktopWidget,
        "network": NetworkDesktopWidget,
        "calendar": CalendarDesktopWidget,
        "note": NoteDesktopWidget,
    }

    def __init__(self, owner):
        self.owner = owner
        self.widgets: dict[str, QWidget] = {}

    # -- persistence ---------------------------------------------------------

    def _settings(self) -> dict:
        settings = self.owner.widget_settings.setdefault("desktop_widgets", {})
        return settings if isinstance(settings, dict) else {}

    def _persist(self):
        self.owner.ui_settings.setValue(
            "widget_settings", json.dumps(self.owner.widget_settings, ensure_ascii=False)
        )

    def accent(self) -> str:
        return str(getattr(self.owner, "accent_hex", "") or "#00ebf5")

    def save_position(self, key: str, pos: QPoint):
        entry = self._settings().setdefault(key, {})
        entry["position"] = {"x": pos.x(), "y": pos.y()}
        self._persist()

    # -- state ---------------------------------------------------------------

    def is_visible(self, key: str) -> bool:
        if key == "weather":
            floating = getattr(self.owner, "detached_weather", None)
            return bool(floating is not None and floating.isVisible())
        if key == "status":
            widget = getattr(self.owner, "status_widget", None)
            return bool(widget is not None and widget.isVisible())
        widget = self.widgets.get(key)
        return bool(widget is not None and widget.isVisible())

    def show(self, key: str, at: QPoint | None = None):
        if key == "weather":
            self.owner.open_detached_weather()
            widget = self.owner.detached_weather
            if at is not None:
                widget.move(self._clamp(at, widget))
                self.owner.save_detached_weather_position(widget)
            return widget
        if key == "status":
            self.owner.widget_settings["status_widget_enabled"] = True
            self._persist()
            self.owner.apply_status_widget_settings()
            widget = self.owner.status_widget
            if at is not None:
                widget.move(self._clamp(at, widget))
                self.owner.save_status_widget_position(widget)
            return widget
        widget = self.widgets.get(key)
        if widget is None:
            widget = self.NEW_WIDGETS[key](self)
            self.widgets[key] = widget
        widget.refresh_style()
        entry = self._settings().setdefault(key, {})
        if at is not None:
            widget.move(self._clamp(at, widget))
        else:
            position = entry.get("position")
            if isinstance(position, dict) and {"x", "y"}.issubset(position):
                widget.move(self._clamp(QPoint(int(position["x"]), int(position["y"])), widget))
            else:
                # default spot: a two-column stack at the right screen edge
                available = self._available()
                index = list(self.NEW_WIDGETS).index(key)
                column, row = divmod(index, 3)
                widget.move(available.right() - (widget.width() + 16) * (column + 1) - 14,
                            available.top() + 100 + 210 * row)
        entry["visible"] = True
        self.save_position(key, widget.pos())
        widget.show()
        widget.raise_()
        return widget

    def hide(self, key: str):
        if key == "weather":
            floating = getattr(self.owner, "detached_weather", None)
            if floating is not None:
                floating.close()  # its closeEvent persists "not visible"
            return
        if key == "status":
            self.owner.close_status_widget()
            return
        widget = self.widgets.get(key)
        if widget is not None:
            widget.hide()
        self._settings().setdefault(key, {})["visible"] = False
        self._persist()

    def restore(self):
        """Re-open the new desktop widgets that were visible last session."""
        for key in self.NEW_WIDGETS:
            if self._settings().get(key, {}).get("visible"):
                self.show(key)

    def refresh_styles(self):
        for widget in self.widgets.values():
            widget.refresh_style()
            widget.refresh()

    # -- geometry ------------------------------------------------------------

    @staticmethod
    def _available() -> QRect:
        screen = QApplication.primaryScreen()
        return screen.availableGeometry() if screen else QRect(0, 0, 1280, 850)

    def _clamp(self, point: QPoint, widget: QWidget) -> QPoint:
        screen = QApplication.screenAt(point) or QApplication.primaryScreen()
        area = screen.availableGeometry() if screen else self._available()
        x = max(area.left(), min(point.x() - widget.width() // 2, area.right() - widget.width()))
        y = max(area.top(), min(point.y() - widget.height() // 2, area.bottom() - widget.height()))
        return QPoint(x, y)
