"""Chat session list, rename/delete/pin and history navigation."""

from __future__ import annotations

import json
import os
import uuid

from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *

from app.diagnostics import ui_trace as _ui_trace
from app.paths import BASE_DIR
from features.chat.widgets import ChatItemWidget


class ChatSessionsMixin:
    """Session/history behavior mixed into JarvisUI."""

    def chat_menu(self, pos, list_widget=None):

        list_widget = list_widget or self.sender()
        if not isinstance(list_widget, QListWidget):
            list_widget = self.chats_list
        item = list_widget.itemAt(pos)

        if not item or not item.data(Qt.ItemDataRole.UserRole):
            return

        menu = QMenu(self)

        menu.setStyleSheet(f"""
        QMenu{{
        background:#1c1c24;
        border:1px solid rgba(255,255,255,40);
        border-radius:15px;
        color:white;
        padding:6px;
        }}

        QMenu::item{{
        padding:6px 8px;
        border-radius:6px;
        }}

        QMenu::item:selected{{
        background:{self.accent_hex};
        }}
        """)

        pin_icon = QIcon(os.path.join(BASE_DIR,"assets","pin.svg"))
        edit_icon = QIcon(os.path.join(BASE_DIR,"assets","pencil.svg"))
        del_icon = QIcon(os.path.join(BASE_DIR,"assets","trash.svg"))

        chat_id = str(item.data(Qt.ItemDataRole.UserRole) or "default")
        widget = list_widget.itemWidget(item)
        pixmap = widget.pin.pixmap() if widget is not None else None
        is_pinned = bool(pixmap is not None and not pixmap.isNull())
        pin_action = menu.addAction(pin_icon, "Открепить" if is_pinned else "Закрепить")
        rename_action = menu.addAction(edit_icon,"Переименовать")
        clear_action = menu.addAction("Очистить историю")
        archive_action = menu.addAction("Архивировать")
        delete_action = menu.addAction(del_icon,"Удалить")

        action = menu.exec(list_widget.mapToGlobal(pos))

        if action == pin_action:
            self.pin_chat(item)

        elif action == rename_action:
            self.rename_chat(item)

        elif action == clear_action:
            self.clear_chat_history(item)

        elif action == archive_action:
            self.archive_chat(item)

        elif action == delete_action:
            self.delete_chat(item)


    # ---------------- PIN CHAT ----------------

    def pin_chat(self, item):

        list_widget = item.listWidget() or self.chats_list
        widget = list_widget.itemWidget(item)

        if not widget:
            return

        chat_id = str(item.data(Qt.ItemDataRole.UserRole) or "default")

        def failed(failure):
            if getattr(failure, "status", None) == 409:
                self.show_chat_notice(
                    "Закреплённые чаты",
                    "Можно закрепить не более четырёх чатов.",
                )
            else:
                self._notify_operation_failure("session-pin", failure)

        self._run_session_operation(
            "session-pin",
            chat_id,
            on_success=lambda _data: self.load_chat_sessions(),
            on_failure=failed,
        )

    _SESSION_OPERATION_LABELS = {
        "session-pin": "закрепить чат",
        "session-rename": "переименовать чат",
        "session-clear": "очистить историю чата",
        "session-delete": "удалить чат",
        "session-archive": "архивировать чат",
    }

    def _notify_operation_failure(self, operation, failure):
        """Show one readable notice for a failed user action.

        Technical detail stays in the local trace (logged by the caller); the
        dialog only receives the already sanitized ``user_message``.
        """
        label = self._SESSION_OPERATION_LABELS.get(operation, "выполнить действие")
        message = str(getattr(failure, "user_message", "") or "").strip()
        if not message:
            message = "Backend не ответил. Попробуйте ещё раз."
        if getattr(self, "_closing_after_jobs", False):
            # Do not open a modal while the window is already shutting down.
            return
        self.show_chat_notice(
            "Действие не выполнено",
            f"Не удалось {label}. {message}",
            error=True,
        )

    def show_chat_notice(self, title: str, text: str, *, error: bool = False) -> None:
        """Show readable Jarvis-styled feedback instead of a native white box."""
        dialog = QMessageBox(self)
        dialog.setWindowTitle(str(title))
        dialog.setText(str(text))
        dialog.setIcon(QMessageBox.Icon.Critical if error else QMessageBox.Icon.Information)
        dialog.setStandardButtons(QMessageBox.StandardButton.Ok)
        dialog.button(QMessageBox.StandardButton.Ok).setText("Понятно")
        dialog.setStyleSheet(f"""
            QMessageBox {{ background:#12151c; color:{self.text_color_hex}; }}
            QLabel {{ color:{self.text_color_hex}; min-width:340px; min-height:32px; }}
            QPushButton {{ background:#00aaff; color:#071116; border:none;
                border-radius:9px; padding:7px 18px; min-width:92px; }}
            QPushButton:hover {{ background:#32c8ff; }}
        """)
        dialog.exec()


    # ---------------- RENAME CHAT ----------------

    def rename_chat(self, item):

        list_widget = item.listWidget() or self.chats_list
        widget = list_widget.itemWidget(item)

        if not widget:
            return

        dialog = QInputDialog(self)
        dialog.setObjectName("renameChatDialog")
        dialog.setWindowTitle("Переименовать чат")
        dialog.setLabelText("Новое название:")
        dialog.setTextValue(widget.label.text())
        dialog.setOkButtonText("Сохранить")
        dialog.setCancelButtonText("Отмена")
        dialog.setStyleSheet(f"""
            QInputDialog#renameChatDialog {{
                background: #12151c; color: {self.text_color_hex};
                border: 1px solid rgba(0,170,255,150); border-radius: 15px;
            }}
            QInputDialog#renameChatDialog QLabel {{ color: {self.text_color_hex}; font-size: 13px; }}
            QInputDialog#renameChatDialog QLineEdit {{
                background: rgba(255,255,255,18); color: {self.text_color_hex};
                border: 1px solid rgba(0,170,255,150); border-radius: 8px;
                padding: 7px 9px;
            }}
            QInputDialog#renameChatDialog QPushButton {{
                background: #00aaff; color: #071116; border: none;
                border-radius: 9px; padding: 7px 16px; min-width: 88px;
            }}
            QInputDialog#renameChatDialog QPushButton:hover {{ background: #32c8ff; }}
        """)
        dialog.resize(390, 150)
        ok = dialog.exec() == QDialog.DialogCode.Accepted
        text = dialog.textValue().strip()

        if ok and text:
            previous_title = widget.label.text()
            widget.label.setText(text)
            chat_id = str(item.data(Qt.ItemDataRole.UserRole) or "default")

            def restore_title(failure):
                try:
                    widget.label.setText(previous_title)
                except RuntimeError:
                    # The list may have been rebuilt while the request was in
                    # flight; the backend state is still reported below.
                    _ui_trace("chat.rename.restore_skipped")
                self._notify_operation_failure("session-rename", failure)

            self._run_session_operation(
                "session-rename",
                chat_id,
                params={"title": text},
                on_failure=restore_title,
            )

    def clear_chat_history(self, item):
        list_widget = item.listWidget() or self.chats_list
        widget = list_widget.itemWidget(item)
        chat_id = str(item.data(Qt.ItemDataRole.UserRole) or "default")
        title = widget.label.text() if widget else "этот чат"
        dialog = QMessageBox(self)
        dialog.setWindowTitle("Очистить историю")
        dialog.setText(f"Очистить всю историю чата «{title}»?")
        dialog.setInformativeText("Сам чат и его название останутся.")
        dialog.setStandardButtons(QMessageBox.StandardButton.Cancel | QMessageBox.StandardButton.Ok)
        dialog.button(QMessageBox.StandardButton.Ok).setText("Очистить")
        dialog.button(QMessageBox.StandardButton.Cancel).setText("Отмена")
        dialog.setStyleSheet(f"""
            QMessageBox {{ background:#12151c; color:{self.text_color_hex}; }}
            QLabel {{ color:{self.text_color_hex}; min-width:320px; }}
            QPushButton {{ background:rgba(255,255,255,18); color:{self.text_color_hex};
                border:1px solid rgba(0,170,255,150); border-radius:9px; padding:7px 16px; }}
            QPushButton:hover {{ background:#00aaff; color:#071116; }}
        """)
        if dialog.exec() != QMessageBox.StandardButton.Ok:
            return

        def cleared(_data):
            if str(getattr(self, "current_chat_id", "default")) == chat_id:
                self.chat_view.page().runJavaScript("window.loadMessages && window.loadMessages([]);")
                self.chat_view.page().runJavaScript(
                    "window.startPolling && window.startPolling(" + json.dumps(chat_id) + ");"
                )

        self._run_session_operation("session-clear", chat_id, on_success=cleared)


    # ---------------- DELETE CHAT ----------------

    def delete_chat(self, item):
        list_widget = item.listWidget() or self.chats_list
        chat_id = str(item.data(Qt.ItemDataRole.UserRole) or "default")
        widget = list_widget.itemWidget(item)
        title = widget.label.text() if widget else "этот чат"

        dialog = QDialog(self)
        dialog.setObjectName("deleteChatDialog")
        dialog.setWindowTitle("Удалить чат")
        dialog.setModal(True)
        dialog.setFixedSize(430, 190)
        dialog.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        # This confirmation must be an opaque modal surface.  Inheriting the
        # translucent window treatment from the HUD makes the desktop and
        # chat list show through the delete action, reducing readability and
        # making the modal boundary look broken.
        dialog.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        dialog.setAutoFillBackground(True)
        dialog.setStyleSheet(f"""
            QDialog#deleteChatDialog {{
                background: #12151c;
                color: {self.text_color_hex};
                border: 1px solid #4b5563;
                border-radius: 15px;
            }}
            QLabel#deleteTitle {{ color: {self.text_color_hex}; font-size: 17px; font-weight: 700; }}
            QLabel#deleteText {{ color: rgba(244,247,250,205); font-size: 13px; }}
            QPushButton {{ min-width: 92px; min-height: 34px; padding: 0 16px;
                border-radius: 9px; border: 1px solid rgba(255,255,255,35);
                color: {self.text_color_hex}; background: rgba(255,255,255,16); }}
            QPushButton:hover {{ background: rgba(255,255,255,28); }}
            QPushButton#deleteConfirm {{ background: #d94b5b; border: none; color: white; }}
            QPushButton#deleteConfirm:hover {{ background: #ed6271; }}
        """)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(24, 22, 24, 18)
        layout.setSpacing(10)
        title_label = QLabel("Удалить чат?")
        title_label.setObjectName("deleteTitle")
        message_label = QLabel(f"Удалить «{title}» вместе со всей историей?")
        message_label.setObjectName("deleteText")
        message_label.setWordWrap(True)
        layout.addWidget(title_label)
        layout.addWidget(message_label)
        layout.addStretch(1)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel_button = QPushButton("Отмена")
        delete_button = QPushButton("Удалить")
        delete_button.setObjectName("deleteConfirm")
        cancel_button.clicked.connect(dialog.reject)
        delete_button.clicked.connect(dialog.accept)
        buttons.addWidget(cancel_button)
        buttons.addWidget(delete_button)
        layout.addLayout(buttons)

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self._request_chat_deletion(chat_id)

    def _request_chat_deletion(self, chat_id):
        """Delete a chat without letting the active voice runtime resurrect it."""
        chat_id = str(chat_id)
        bound_chat = str(getattr(self, "_voice_chat_id", "") or "")
        if bound_chat and bound_chat == chat_id and getattr(self, "jarvis_state", False):
            def stopped(_data):
                self._voice_chat_id = ""
                self._set_assistant_ui(False, "Голос остановлен перед удалением чата")
                self._delete_chat_now(chat_id)

            self._run_network_operation(
                "voice-stop",
                stopped,
                lambda _error: self._delete_chat_now(chat_id),
            )
            return
        if bound_chat == chat_id:
            self._voice_chat_id = ""
        self._delete_chat_now(chat_id)

    def _delete_chat_now(self, chat_id):
        self._run_session_operation(
            "session-delete",
            chat_id,
            on_success=lambda _data: self._after_chat_deleted(chat_id),
        )

    def _after_chat_deleted(self, chat_id):
        chat_id = str(chat_id)
        self._remove_chat_item(chat_id)
        if str(getattr(self, "current_chat_id", "")) == chat_id:
            # A deleted id must not stay selected: the next message or voice
            # turn would recreate the session the user just removed.
            self.current_chat_id = "default"
            self._refresh_active_chat_visuals()
            if hasattr(self, "chat_view"):
                self.chat_view.page().runJavaScript(
                    "window.setCurrentChatId && window.setCurrentChatId(\"default\");"
                )
            self.load_chat_history()
        self.load_chat_sessions()
        if hasattr(self, "history_list"):
            self.load_history_sessions()

    def archive_chat(self, item):
        chat_id = str(item.data(Qt.ItemDataRole.UserRole) or "default")
        self._run_session_operation(
            "session-archive",
            chat_id,
            on_success=lambda _data: self._remove_chat_item(chat_id),
        )


    # ---------------- ADD CHAT ITEM ----------------

    def add_chat_item(self, text, pinned=False, chat_id="default", list_widget=None):

        list_widget = list_widget or self.chats_list

        item = QListWidgetItem()
        item.setData(Qt.ItemDataRole.UserRole, str(chat_id))

        chat_id = str(chat_id)
        widget = ChatItemWidget(text, pinned, mode=getattr(self, "_session_modes", {}).get(chat_id))
        widget.set_unread(
            chat_id in getattr(self, "_unread_chat_ids", set())
            and chat_id != str(getattr(self, "current_chat_id", "default")),
            self.accent_hex,
        )

        # Keep the QListWidget item geometry aligned with ChatItemWidget.
        # A larger item hint made the fourth card spill into the scrollbar
        # area even though the widget itself was visually reduced to 32 px.
        item.setSizeHint(QSize(max(1, list_widget.viewport().width() - 8), 26))

        _ui_trace(
            "chat_item.add",
            pinned=pinned,
            chat_id=chat_id,
            viewport=(list_widget.viewport().width(), list_widget.viewport().height()),
            list_geometry=list_widget.geometry().getRect(),
            item_width=item.sizeHint().width(),
        )

        list_widget.addItem(item)
        list_widget.setItemWidget(item, widget)

        widget.menu_btn.clicked.connect(
            lambda: self.chat_menu(list_widget.visualItemRect(item).center(), list_widget)
        )

    def load_chat_sessions(self):
        if self._closing_after_jobs:
            return
        _ui_trace("chat_sessions.load.begin")
        if self._sessions_read_pending:
            self._sessions_reload_requested = True
            return
        self._sessions_read_pending = True
        self._run_network_operation("sessions", self._apply_chat_sessions, self._chat_sessions_failed)

    def _apply_chat_sessions(self, data):
        self._sessions_read_pending = False
        if not isinstance(data, dict) or not isinstance(data.get("sessions"), list):
            self._chat_sessions_failed("некорректный ответ backend")
            return
        sessions = [
            session
            for session in data["sessions"]
            if not isinstance(session, dict)
            or str(session.get("mode") or "").upper() != "GAME"
        ]
        self.pinned_chats_list.clear()
        self.chats_list.clear()
        self._session_modes = {
            str(session.get("id") or "default"): session.get("mode")
            for session in sessions
            if isinstance(session, dict)
        }
        pinned_sessions = [session for session in sessions if bool(session.get("pinned"))][:4]
        recent_limit = 8 if bool(
            getattr(self, "_fullscreen_mode", False) or self.isMaximized() or self.isFullScreen()
        ) else 4
        recent_sessions = [session for session in sessions if not bool(session.get("pinned"))]
        activity = getattr(self, "_recent_chat_activity", {})
        recent_sessions.sort(
            key=lambda session: activity.get(str(session.get("id") or "default"), 0),
            reverse=True,
        )
        recent_sessions = recent_sessions[:recent_limit]

        for session in pinned_sessions:
            self.add_chat_item(
                str(session.get("title") or "Новый чат"),
                True,
                str(session.get("id") or "default"),
                self.pinned_chats_list,
            )
        if recent_sessions:
            for session in recent_sessions:
                self.add_chat_item(
                    str(session.get("title") or "Новый чат"),
                    False,
                    str(session.get("id") or "default"),
                )
        if not pinned_sessions and not recent_sessions:
            self.add_chat_item("JARVIS CHAT", chat_id="default")
        current_chat_id = str(getattr(self, "current_chat_id", "default"))
        for list_widget in (self.pinned_chats_list, self.chats_list):
            for index in range(list_widget.count()):
                item = list_widget.item(index)
                if str(item.data(Qt.ItemDataRole.UserRole) or "") == current_chat_id:
                    list_widget.setCurrentItem(item)
                widget = list_widget.itemWidget(item)
                if isinstance(widget, ChatItemWidget):
                    item_chat_id = str(item.data(Qt.ItemDataRole.UserRole) or "")
                    widget.set_active(item_chat_id == current_chat_id, self.accent_hex)
                    widget.set_unread(
                        item_chat_id in getattr(self, "_unread_chat_ids", set()),
                        self.accent_hex,
                    )
        _ui_trace(
            "chat_sessions.load.end",
            pinned_count=self.pinned_chats_list.count(),
            recent_count=self.chats_list.count(),
            pinned_geometry=self.pinned_chats_list.geometry().getRect(),
            pinned_viewport=(self.pinned_chats_list.viewport().width(), self.pinned_chats_list.viewport().height()),
        )
        self._refresh_sidebar_layout()
        if self._sessions_reload_requested:
            self._sessions_reload_requested = False
            self.load_chat_sessions()

    def _chat_sessions_failed(self, error):
        self._sessions_read_pending = False
        _ui_trace("chat_sessions.load.failed", error=error)
        if not self.pinned_chats_list.count() and not self.chats_list.count():
            unavailable = QListWidgetItem("Список чатов недоступен")
            unavailable.setFlags(Qt.ItemFlag.NoItemFlags)
            self.chats_list.addItem(unavailable)
        if self._sessions_reload_requested:
            self._sessions_reload_requested = False
            self.load_chat_sessions()

    def _refresh_active_chat_visuals(self) -> None:
        """Keep pinned and recent chat cards in sync with current_chat_id."""
        current_chat_id = str(getattr(self, "current_chat_id", "default"))
        for list_widget in (
            getattr(self, "pinned_chats_list", None),
            getattr(self, "chats_list", None),
        ):
            if list_widget is None:
                continue
            for index in range(list_widget.count()):
                item = list_widget.item(index)
                widget = list_widget.itemWidget(item)
                if isinstance(widget, ChatItemWidget):
                    item_chat_id = str(item.data(Qt.ItemDataRole.UserRole) or "")
                    widget.set_active(item_chat_id == current_chat_id, self.accent_hex)
                    widget.set_unread(
                        item_chat_id in getattr(self, "_unread_chat_ids", set()),
                        self.accent_hex,
                    )

    def select_chat_item(self, item):
        chat_id = str(item.data(Qt.ItemDataRole.UserRole) or "default")
        self._stop_voice_chat_before_switch(chat_id)
        self.current_chat_id = chat_id
        self._unread_chat_ids.discard(chat_id)
        self._refresh_active_chat_visuals()
        # Chat cards live outside the main navigation QListWidget.  Clear the
        # previous navigation selection so that opening a chat from the pinned
        # or recent lists cannot leave "Настройки" highlighted on top of the
        # chat page.
        if hasattr(self, "menu"):
            blocked = self.menu.blockSignals(True)
            self.menu.setCurrentRow(-1)
            self.menu.blockSignals(blocked)
        self.set_settings_header_visible(False)
        self.pages.setCurrentIndex(1)
        self.chat_view.page().runJavaScript(
            "window.setCurrentChatId && window.setCurrentChatId(" + json.dumps(chat_id) + ");"
        )
        self.load_chat_history()

    def load_history_sessions(self):
        if not hasattr(self, "history_list"):
            return
        self._history_sessions_generation += 1
        generation = self._history_sessions_generation
        self.history_hint.setText("Загрузка истории чатов…")
        self.refresh_history_button.setEnabled(False)
        self._run_network_operation(
            "history-sessions",
            lambda data: self._apply_history_sessions(data, generation),
            lambda error: self._history_sessions_failed(error, generation),
        )

    def _history_sessions_failed(self, _error, generation):
        if generation != self._history_sessions_generation:
            return
        self.refresh_history_button.setEnabled(True)
        self.history_hint.setText("Не удалось обновить историю. Нажмите «ОБНОВИТЬ» для повтора.")

    def _apply_history_sessions(self, data, generation):
        if generation != self._history_sessions_generation:
            return
        sessions = data.get("sessions") if isinstance(data, dict) else None
        if not isinstance(sessions, list) or any(not isinstance(item, dict) for item in sessions):
            self._history_sessions_failed("invalid response", generation)
            return
        sessions = [
            session
            for session in sessions
            if str(session.get("mode") or "").upper() != "GAME"
        ]
        self.refresh_history_button.setEnabled(True)
        self._history_sessions = sessions
        self.render_history_sessions()

    def render_history_sessions(self):
        """Draw the history list: search filter, active/archive view, row actions."""
        if not hasattr(self, "history_list"):
            return
        sessions = list(getattr(self, "_history_sessions", []) or [])
        search = getattr(self, "history_search", None)
        query = " ".join(str(search.text() if search is not None else "").lower().replace("ё", "е").split())
        toggle = getattr(self, "history_archive_toggle", None)
        show_archive = bool(toggle is not None and toggle.isChecked())
        shown = [
            session for session in sessions
            if bool(session.get("archived")) == show_archive
            and (not query or query in str(session.get("title") or "").lower().replace("ё", "е"))
        ]
        if show_archive:
            hint = "Архив пуст" if not shown else "Архивированные чаты. «Вернуть» возвращает чат в список."
        elif query and not shown:
            hint = "Ничего не найдено"
        else:
            hint = "Выберите чат, чтобы открыть его историю"
        self.history_hint.setText(hint)
        self.history_list.clear()
        for session in shown:
            chat_id = str(session.get("id") or "default")
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, chat_id)
            # Keep an actual right-side gutter: a size hint equal to the viewport
            # width clips the rounded edge at fractional Windows DPI.
            item.setSizeHint(QSize(max(1, self.history_list.viewport().width() - 12), 64))
            row = QWidget()
            row.setObjectName("historyRow")
            row.setProperty("active", chat_id == str(getattr(self, "current_chat_id", "default")))
            row.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            row.setAutoFillBackground(False)
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(16, 9, 16, 9)
            row_layout.setSpacing(6)
            text_box = QVBoxLayout()
            text_box.setSpacing(3)
            title = QLabel(str(session.get("title") or "Новый чат"))
            title.setStyleSheet("font-size:14px; color:white;")
            title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            details = QLabel(
                "Архив" if session.get("archived") else
                ("Закреплён" if session.get("pinned") else "Недавний")
            )
            details.setStyleSheet("font-size:11px; color:#888;")
            text_box.addWidget(title)
            text_box.addWidget(details)
            row_layout.addLayout(text_box, 1)
            row.label = title  # shared rename/delete dialogs read the title here
            if chat_id != "default":
                actions = (
                    ("Переименовать", "historyRowAction", lambda _=False, cid=chat_id, t=title: self.rename_history_chat(cid, t)),
                    ("Вернуть" if session.get("archived") else "В архив", "historyRowAction",
                     lambda _=False, cid=chat_id: self.toggle_history_archive(cid)),
                    ("Удалить", "historyRowDelete", lambda _=False, it=item: self.delete_chat(it)),
                )
                for text, name, handler in actions:
                    button = QToolButton()
                    button.setObjectName(name)
                    button.setText(text)
                    button.setCursor(Qt.CursorShape.PointingHandCursor)
                    button.clicked.connect(handler)
                    row_layout.addWidget(button)
            self.history_list.addItem(item)
            self.history_list.setItemWidget(item, row)

    def _refresh_after_history_change(self, _data=None):
        self.load_history_sessions()
        self.load_chat_sessions()

    def rename_history_chat(self, chat_id, title_label):
        dialog = QInputDialog(self)
        dialog.setWindowTitle("Переименовать чат")
        dialog.setLabelText("Новое название:")
        dialog.setTextValue(title_label.text())
        dialog.setOkButtonText("Сохранить")
        dialog.setCancelButtonText("Отмена")
        dialog.setStyleSheet(
            "QInputDialog { background: #12151c; } QLabel { color: white; font-size: 13px; }"
            "QLineEdit { background: rgba(255,255,255,18); color: white; border: 1px solid rgba(0,170,255,150);"
            " border-radius: 8px; padding: 7px 9px; }"
            "QPushButton { background: #0a86c8; color: white; border: none; border-radius: 9px;"
            " padding: 7px 16px; min-width: 88px; }"
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        text = dialog.textValue().strip()
        if not text or text == title_label.text():
            return
        self._run_session_operation(
            "session-rename", str(chat_id), params={"title": text},
            on_success=self._refresh_after_history_change,
        )

    def toggle_history_archive(self, chat_id):
        chat_id = str(chat_id)

        def done(data):
            if str(getattr(self, "current_chat_id", "")) == chat_id and isinstance(data, dict) and data.get("archived"):
                self._remove_chat_item(chat_id)
            self._refresh_after_history_change()

        self._run_session_operation("session-archive", chat_id, on_success=done)

    def open_history_chat(self, item):
        chat_id = str(item.data(Qt.ItemDataRole.UserRole) or "default")
        self._stop_voice_chat_before_switch(chat_id)
        self.current_chat_id = chat_id
        self._refresh_active_chat_visuals()
        self.pages.setCurrentIndex(1)
        self.chat_view.page().runJavaScript(
            "window.setCurrentChatId && window.setCurrentChatId(" + json.dumps(chat_id) + ");"
        )
        self.load_chat_history()

    def create_new_chat(self):
        self._stop_voice_chat_before_switch("draft")
        self.current_chat_id = "draft_" + uuid.uuid4().hex
        self._refresh_active_chat_visuals()
        self.pages.setCurrentIndex(1)
        # A new chat must reflect the provider/model saved in AI settings.
        self.load_chat_model()
        self.composer.message_input.clear()
        self.chat_view.page().runJavaScript(
            "window.setCurrentChatId && window.setCurrentChatId(" + json.dumps(self.current_chat_id) + ");"
        )
        self.chat_view.page().runJavaScript("window.loadMessages && window.loadMessages([]);")
        self.chat_view.page().runJavaScript(
            "window.startPolling && window.startPolling(" + json.dumps(self.current_chat_id) + ");"
        )
