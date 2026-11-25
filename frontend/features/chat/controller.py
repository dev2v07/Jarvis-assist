"""Chat request lifecycle, streaming deltas and history rendering."""

from __future__ import annotations

import json
import threading
import time
import uuid
from datetime import datetime

from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *

from app.api import API_ROOT
from app.diagnostics import ui_trace as _ui_trace
from features.chat.dialogs import JarvisChatProfileDialog, JarvisChatSettingsDialog
from features.chat.runtime_delta import RuntimeDeltaWorker


class ChatControllerMixin:
    """Methods mixed into JarvisUI; they use the window's existing state."""

    def _mark_chat_activity(self, chat_id, *, unread=False):
        """Bump recents and optionally unread for any input source."""
        chat_id = str(chat_id or "")
        if not chat_id:
            return
        self._recent_chat_sequence = int(
            getattr(self, "_recent_chat_sequence", 0)
        ) + 1
        activity = getattr(self, "_recent_chat_activity", None)
        if activity is None:
            activity = {}
            self._recent_chat_activity = activity
        activity[chat_id] = self._recent_chat_sequence
        if unread and chat_id != str(getattr(self, "current_chat_id", "")):
            unread_ids = getattr(self, "_unread_chat_ids", None)
            if unread_ids is None:
                unread_ids = set()
                self._unread_chat_ids = unread_ids
            unread_ids.add(chat_id)
        if hasattr(self, "load_chat_sessions"):
            self.load_chat_sessions()

    def send_command(self, text=None, attachments=None, _chat_id=None):
        if text is None:
            text = self.composer.message_input.toPlainText().strip()
        attachments = attachments or []
        text = str(text).strip()
        if not text and not attachments:
            return
        if getattr(self, "_chat_request_in_flight", False):
            # The composer has already cleared its draft.  Returning here lost
            # the message, e.g. when the user pressed «Стоп» and immediately
            # sent the next one while the cancelled turn was still closing.
            # Keep it and send it, in its own chat, right after this turn.
            queued = getattr(self, "_queued_chat_sends", None)
            if queued is None:
                queued = []
                self._queued_chat_sends = queued
            queued.append((text, list(attachments), str(getattr(self, "current_chat_id", "default"))))
            self._set_chat_status_override(
                "#00aaff", "Сообщение будет отправлено после текущего ответа", 30.0
            )
            return

        target_chat_id = str(_chat_id or getattr(self, "current_chat_id", "default"))
        display_text = text or "[Вложение]"
        if target_chat_id == str(getattr(self, "current_chat_id", "default")):
            local_user_id = self.add_message(display_text, True, attachments=attachments)
        else:
            # Queued for a chat the user has left: the history reload shows it.
            local_user_id = None
        self._chat_request_local_id = local_user_id
        self._chat_request_display_text = display_text
        self._chat_request_chat_id = target_chat_id
        self._recent_chat_sequence += 1
        self._recent_chat_activity[str(self._chat_request_chat_id)] = self._recent_chat_sequence
        self.load_chat_sessions()
        self._chat_request_turn_id = str(uuid.uuid4())
        self._chat_request_cancelled = False
        self._chat_request_in_flight = True
        self._chat_overlay_generation = getattr(self, "_chat_overlay_generation", 0) + 1
        self._set_chat_status_override("#00aaff", "Jarvis обрабатывает запрос", 90.0)
        self._set_text_turn_overlay_state("processing")
        self._chat_request_processing_id = (
            self.add_message("[Processing...]", False, status="processing")
            if target_chat_id == str(getattr(self, "current_chat_id", "default"))
            else None
        )
        self.composer.set_sending(True)
        self._run_network_operation(
            "chat-send",
            self._chat_request_finished,
            self._chat_request_failed,
            payload={
                "message": text,
                "attachments": attachments,
                "chat_id": self._chat_request_chat_id,
                "turn_id": self._chat_request_turn_id,
                "custom_instructions": str(self.ui_settings.value("custom_instructions", "") or ""),
                "preferred_address": str(self.ui_settings.value("preferred_address", "") or ""),
                "chat_system_prompt": str(self.ui_settings.value("chat_system_prompt", "") or ""),
            },
        )
        self._start_runtime_delta_worker()

    def _start_runtime_delta_worker(self):
        self._stop_runtime_delta_worker()
        turn_id = getattr(self, "_chat_request_turn_id", "")
        if not turn_id:
            return
        self._runtime_delta_generation += 1
        generation = self._runtime_delta_generation
        worker = RuntimeDeltaWorker(turn_id, API_ROOT)

        def apply_delta(text):
            if self._runtime_delta_generation == generation:
                self._apply_runtime_delta(text)

        def apply_stage(text):
            if self._runtime_delta_generation == generation:
                self._apply_runtime_stage(text)

        def finish():
            self._runtime_delta_done(generation, worker)

        worker.delta.connect(apply_delta, Qt.ConnectionType.QueuedConnection)
        worker.stage.connect(apply_stage, Qt.ConnectionType.QueuedConnection)
        worker.finished.connect(finish, Qt.ConnectionType.QueuedConnection)
        thread = threading.Thread(
            target=worker.run,
            name=f"jarvis-runtime-delta-{turn_id[:8]}",
            daemon=True,
        )
        self._runtime_delta_worker = worker
        self._runtime_delta_thread = thread
        thread.start()

    def _stop_runtime_delta_worker(self):
        worker = getattr(self, "_runtime_delta_worker", None)
        if worker:
            worker.request_stop()

    @Slot(str)
    def _apply_runtime_delta(self, accumulated):
        if getattr(self, "_chat_request_cancelled", False):
            return
        if self.current_chat_id != getattr(self, "_chat_request_chat_id", "default"):
            return
        processing_id = getattr(self, "_chat_request_processing_id", None)
        if not processing_id or not accumulated:
            return
        self.chat_view.page().runJavaScript(
            "window.updateMessage && window.updateMessage(" + json.dumps({
                "id": processing_id,
                "role": "assistant",  # same role as the placeholder and the final reply
                "content": accumulated,
                "status": "processing",
                "attachments": [], "reactions": [], "pinned": False,
            }, ensure_ascii=False) + ");"
        )

    @Slot(str)
    def _apply_runtime_stage(self, text):
        if getattr(self, "_chat_request_cancelled", False):
            return
        if hasattr(self, "assistant_label") and text:
            self.assistant_label.setText(str(text))

    def _runtime_delta_done(self, generation, worker):
        worker.deleteLater()
        if generation != self._runtime_delta_generation:
            return
        if self._runtime_delta_worker is not worker:
            return
        self._runtime_delta_thread = None
        self._runtime_delta_worker = None

    @Slot()
    def cancel_chat_request(self):
        turn_id = getattr(self, "_chat_request_turn_id", "")
        if not turn_id or not getattr(self, "_chat_request_in_flight", False):
            return
        self._chat_request_cancelled = True
        self._stop_runtime_delta_worker()
        self.composer.set_sending(False, "Запрос отменён")
        processing_id = getattr(self, "_chat_request_processing_id", None)
        if processing_id:
            self.chat_view.page().runJavaScript(
                "window.removeMessage && window.removeMessage(" + json.dumps(processing_id) + ");"
            )
        def cancel_failed(_error):
            _ui_trace("chat.cancel.failed", turn_id=str(turn_id))
            self._set_chat_status_override("#ff3b4d", "Не удалось остановить ответ", 5.0)

        self._run_network_operation(
            "chat-cancel",
            lambda _data: None,
            cancel_failed,
            params={"turn_id": turn_id},
        )

    @Slot(object)
    def _chat_request_finished(self, data):
        self._stop_runtime_delta_worker()
        if getattr(self, "_chat_request_cancelled", False):
            self._chat_request_done()
            return
        metrics = data.get("last_turn_metrics") or data.get("metrics") or {}
        route = str(metrics.get("route") or data.get("route") or "").lower()
        if route in {"knowledge", "library", "local_response", "conversational", "instant"}:
            self._set_chat_status_override("#00aaff", "Модель готова · ответ из локальной библиотеки", 8.0)
        else:
            self._set_chat_status_override("#00aaff", "Jarvis отвечает", 8.0)
        response_chat_id = str(getattr(self, "_chat_request_chat_id", "default"))
        if str(self.current_chat_id) != response_chat_id:
            self._unread_chat_ids.add(response_chat_id)
        self._set_text_turn_overlay_state("speaking", duration_ms=3200)
        cached = data.get("attachments") or []
        if cached:
            self.chat_view.page().runJavaScript(
                "window.updateMessage && window.updateMessage(" + json.dumps({
                    "id": self._chat_request_local_id,
                    "role": "user",
                    "content": self._chat_request_display_text,
                    "attachments": cached,
                    "created_at": datetime.now().isoformat(timespec="seconds"),
                    "reactions": [], "pinned": False,
                }, ensure_ascii=False) + ");"
            )
        processing_id = getattr(self, "_chat_request_processing_id", None)
        if processing_id and self.current_chat_id == getattr(self, "_chat_request_chat_id", "default"):
            self.chat_view.page().runJavaScript(
                "window.updateMessage && window.updateMessage(" + json.dumps({
                    "id": processing_id,
                    "role": "assistant",  # same role as the placeholder and the final reply
                    "content": "[Typing...]",
                    "status": "processing",
                    "attachments": [], "reactions": [], "pinned": False,
                }, ensure_ascii=False) + ");"
            )
            QTimer.singleShot(140, lambda payload=data: self._complete_processing_message(payload))
        elif self.current_chat_id == getattr(self, "_chat_request_chat_id", "default"):
            self.add_message(data.get("response", "Нет ответа"), False)
        self.load_chat_sessions()
        self._chat_request_done()

    def _complete_processing_message(self, data):
        if self.current_chat_id != getattr(self, "_chat_request_chat_id", "default"):
            return
        processing_id = getattr(self, "_chat_request_processing_id", None)
        if processing_id:
            self.chat_view.page().runJavaScript(
                "window.completeProcessingMessage && window.completeProcessingMessage(" +
                json.dumps(processing_id) + "," + json.dumps({
                    "id": data.get("message_id") or f"local_{uuid.uuid4().hex}",
                    "role": "assistant",
                    "content": data.get("response", "Нет ответа"),
                    "status": "sent",
                    "attachments": [], "reactions": [], "pinned": False,
                    "created_at": datetime.now().isoformat(timespec="seconds"),
                }, ensure_ascii=False) + ");"
            )
        else:
            self.add_message(data.get("response", "Нет ответа"), False)
        self._chat_request_processing_id = None

    @Slot(str)
    def _chat_request_failed(self, error):
        self._stop_runtime_delta_worker()
        if getattr(self, "_chat_request_cancelled", False):
            self._chat_request_done()
            return
        if self.current_chat_id == getattr(self, "_chat_request_chat_id", "default"):
            processing_id = getattr(self, "_chat_request_processing_id", None)
            if processing_id:
                self.chat_view.page().runJavaScript(
                    "window.removeMessage && window.removeMessage(" + json.dumps(processing_id) + ");"
                )
            reason = str(error or "").strip()
            self.add_message(f"Ошибка ответа: {reason}" if reason else "Ошибка соединения", False)
        self.composer.set_sending(False, "Не удалось отправить сообщение")
        self._set_chat_status_override("#ff3b4d", "Ошибка ответа Jarvis", 8.0)
        self._set_text_turn_overlay_state("waiting")
        self._chat_request_done()

    @Slot()
    def _chat_request_done(self):
        self.composer.set_sending(False)
        self._chat_request_in_flight = False
        self._chat_request_thread = None
        self._chat_request_worker = None
        queued = getattr(self, "_queued_chat_sends", None)
        if queued:
            text, attachments, chat_id = queued.pop(0)
            QTimer.singleShot(
                0,
                lambda: self.send_command(text, attachments, _chat_id=chat_id),
            )

    def _set_chat_status_override(self, color: str, tooltip: str, seconds: float = 0.0) -> None:
        """Keep ordinary text turns visible in the same status indicator as voice turns."""
        self._chat_status_override = (str(color), str(tooltip), time.monotonic() + max(0.0, seconds))
        self._set_chat_status_dot(color, tooltip)

    def _set_text_turn_overlay_state(self, state: str, duration_ms: int = 0) -> None:
        """Reflect a normal chat request in an already-open Voice Mode surface."""
        overlay = getattr(self, "voice_mode_overlay", None)
        if overlay is None or not overlay.isVisible():
            return
        generation = getattr(self, "_chat_overlay_generation", 0)
        overlay.set_state(state)
        if state == "speaking":
            overlay.set_voice_activity(0.75, True)
        elif state == "processing":
            overlay.set_voice_activity(0.45, True)
        if duration_ms > 0:
            QTimer.singleShot(duration_ms, lambda: (
                overlay.set_state("waiting")
                if getattr(self, "_chat_overlay_generation", 0) == generation and overlay.isVisible()
                else None
            ))

    # ---------------- CHAT ----------------

    def _on_chat_frontend_loaded(self, ok):
        if not ok:
            return
        theme = {
            "accent": self.accent_hex,
            "accent_color": self.accent_hex,
            "user_avatar_path": self._profile_avatar_url(),
            "accent_hover": self.accent_color.lighter(120).name(),
            # Chat readability is intentionally independent of the app HUD
            # font. Use the neutral system stack used by Codex-like clients.
            "font_family": "Inter, Segoe UI, Arial, sans-serif",
            "font_size": 14,
            "show_avatars": self.ui_settings.value("chat_show_avatars", True, type=bool),
            "show_timestamps": self.ui_settings.value("chat_show_timestamps", True, type=bool),
            "media_autoplay": self.ui_settings.value("chat_media_autoplay", False, type=bool),
            "incoming_bubble_acrylic": self.ui_settings.value("chat_incoming_acrylic", False, type=bool),
            "outgoing_bubble_acrylic": self.ui_settings.value("chat_outgoing_acrylic", False, type=bool),
            "compact_mode": self.ui_settings.value("chat_compact_mode", False, type=bool),
            "chat_history_page_size": int(self.ui_settings.value("chat_history_page_size", 25)),
            "incoming_bubble_opacity": 0.72,
            "outgoing_bubble_opacity": 1.0,
        }
        self.chat_view.page().runJavaScript(
            "window.applyThemeSettings && window.applyThemeSettings(" +
            json.dumps(theme, ensure_ascii=False) + ");"
        )
        self.chat_view.page().runJavaScript(
            "window.applyChatPreferences && window.applyChatPreferences(" +
            json.dumps(theme, ensure_ascii=False) + ");"
        )
        # The page is populated from Jarvis' 8000 API by the native host.  Set
        # the same origin for media-cache URLs; leaving the HTML fallback
        # (8765, the old donor service) produces broken GIF/image elements in
        # message bubbles even when the attachment itself is cached correctly.
        self.chat_view.page().runJavaScript(
            "window.setBackendBaseUrl && window.setBackendBaseUrl(" +
            json.dumps(API_ROOT) + ");"
        )
        self.chat_view.page().runJavaScript(
            "window.setCurrentChatId && window.setCurrentChatId(" +
            json.dumps(getattr(self, "current_chat_id", "default")) + ");"
        )
        self.load_chat_history()

    def open_chat_emote_picker(self):
        """Open Crazy Tad's real HTML picker next to the native composer."""
        self.composer.capture_picker_cursor()
        self.chat_view.page().runJavaScript(
            "window.openEmojiPicker && window.openEmojiPicker();"
        )

    def open_chat_settings(self):
        dialog = JarvisChatSettingsDialog(self)
        dialog.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, self.visual_settings["transparent_background"])
        dialog.setWindowOpacity(self.visual_settings["window_opacity"] / 100.0)
        dialog.setStyleSheet(self.dialog_stylesheet())
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.apply_chat_preferences(dialog.values())

    def show_chat_profile(self):
        dialog = JarvisChatProfileDialog(self)
        dialog.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, self.visual_settings["transparent_background"])
        dialog.setWindowOpacity(self.visual_settings["window_opacity"] / 100.0)
        dialog.setStyleSheet(self.dialog_stylesheet())
        dialog.show()
        self._chat_profile_dialog = dialog

    def apply_chat_preferences(self, values):
        keys = {
            "incoming_bubble_acrylic": "chat_incoming_acrylic",
            "outgoing_bubble_acrylic": "chat_outgoing_acrylic",
            "show_avatars": "chat_show_avatars",
            "show_timestamps": "chat_show_timestamps",
            "compact_mode": "chat_compact_mode",
            "media_autoplay": "chat_media_autoplay",
            "chat_history_page_size": "chat_history_page_size",
        }
        for key, setting_key in keys.items():
            if key in values:
                self.ui_settings.setValue(setting_key, values[key])
        payload = {
            "accent_color": self.accent_hex,
            "user_avatar_path": self._profile_avatar_url(),
            **values,
        }
        self.chat_view.page().runJavaScript(
            "window.applyThemeSettings && window.applyThemeSettings(" + json.dumps(payload, ensure_ascii=False) + ");"
        )
        self.chat_view.page().runJavaScript(
            "window.applyChatPreferences && window.applyChatPreferences(" + json.dumps(payload, ensure_ascii=False) + ");"
        )

    def load_chat_history(self):
        try:
            page_size = int(self.ui_settings.value("chat_history_page_size", 25))
        except (TypeError, ValueError):
            page_size = 25
        chat_id = str(getattr(self, "current_chat_id", "default"))
        self._chat_history_generation += 1
        generation = self._chat_history_generation
        if self._displayed_chat_id != chat_id:
            self._displayed_chat_id = chat_id
            self.chat_view.page().runJavaScript("window.loadMessages && window.loadMessages([]);")
        self._run_network_operation(
            "chat-history",
            lambda data: self._apply_chat_history(data, chat_id, generation),
            lambda error: self._chat_history_failed(error, chat_id, generation),
            params={"chat_id": chat_id, "limit": max(10, min(100, page_size)), "latest": "true"},
        )

    def _apply_chat_history(self, data, chat_id, generation):
        if generation != self._chat_history_generation or chat_id != str(self.current_chat_id):
            return
        messages = data.get("messages") if isinstance(data, dict) else None
        if not isinstance(messages, list):
            self._chat_history_failed("invalid response", chat_id, generation)
            return
        self.chat_view.page().runJavaScript(
            "window.loadMessages && window.loadMessages(" +
            json.dumps(messages, ensure_ascii=False) + ");"
        )
        # Existing chats need the same live updates as a newly created one.
        # The JS side owns the single polling loop and stops the previous chat.
        self.chat_view.page().runJavaScript(
            "window.startPolling && window.startPolling(" +
            json.dumps(chat_id) + ");"
        )

    def _chat_history_failed(self, _error, chat_id, generation):
        if generation != self._chat_history_generation or chat_id != str(self.current_chat_id):
            return
        self._set_chat_status_override("#ff3b4d", "Не удалось загрузить историю чата", 8.0)
        self.chat_view.page().runJavaScript(
            "window.showNotification && window.showNotification(" +
            json.dumps("Не удалось загрузить историю чата. Повторите открытие чата.") +
            ", 'error');"
        )
        self.chat_view.page().runJavaScript(
            "window.startPolling && window.startPolling(" +
            json.dumps(getattr(self, "current_chat_id", "default")) + ");"
        )

    def add_message(self, text, user, attachments=None, status=""):
        message_id = f"local_{uuid.uuid4().hex}"
        message = {
            "id": message_id,
            "role": "user" if user else "assistant",
            "content": str(text),
            "status": status,
            "attachments": list(attachments or []),
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "reactions": [],
            "pinned": False,
        }
        self.chat_view.page().runJavaScript(
            "window.appendMessage && window.appendMessage(" +
            json.dumps(message, ensure_ascii=False) + ");"
        )
        return message_id
