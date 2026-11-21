"""QWebChannel adapter for the embedded chat renderer."""

from __future__ import annotations

import json
from pathlib import Path

import requests
from PySide6.QtCore import QObject, QUrl, Slot
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QMessageBox

from app.api import API_ROOT
from app.diagnostics import ui_trace
from app.paths import BASE_DIR
from features.chat.dialogs import NativeVideoDialog


class JarvisChatBridge(QObject):
    """Small WebChannel adapter for the imported Crazy Tad chat renderer."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window

    @Slot(str)
    def replyToMessage(self, message_id):
        self.window.composer.set_reply(str(message_id), f"Сообщение {message_id}")

    @Slot()
    def clearReply(self):
        self.window.composer.clear_reply()

    @Slot(str)
    def insertEmoji(self, emoji):
        self.window.composer.insert_emoji_at_picker_cursor(str(emoji))

    @Slot(str)
    def queueAttachment(self, payload):
        """Queue the same semantic attachment payload as Crazy Tad's picker.

        The donor picker sends either a relative preview/media descriptor or a
        Crazy Tad sticker filename. Keep its kind/pack/item metadata so the
        composer and backend do not mistake a mult for a pinned message.
        """
        try:
            value = json.loads(payload) if isinstance(payload, str) else payload
        except (TypeError, ValueError):
            value = payload
        if isinstance(value, dict):
            relative = value.get("preview_path") or value.get("path") or value.get("media_path")
            path = (Path(BASE_DIR) / "assets" / "CHAT" / str(relative)).resolve() if relative else None
            kind = str(value.get("kind") or value.get("type") or "mult")
            pack_id = str(value.get("pack_id") or value.get("pack") or "")
            item_id = str(value.get("item_id") or value.get("id") or value.get("file") or "")
            send_mode = str(value.get("send_mode") or "")
            fallback = str(value.get("fallback") or "")
            if (pack_id, kind) not in {("mailru_agent", "mult"), ("telegram_retro", "sticker")}:
                return
            if send_mode != "draft_attachment":
                return
        else:
            path = (Path(BASE_DIR) / "assets" / "CHAT" / "stickers" / "crazy_tad" / str(value)).resolve() if value else None
            kind, pack_id, item_id, send_mode = "sticker", "crazy_tad", str(value or ""), "draft_attachment"
        if path:
            assets_root = (Path(BASE_DIR) / "assets" / "CHAT").resolve()
            try:
                path.relative_to(assets_root)
            except ValueError:
                return
            self.window.composer.add_attachment(
                path, kind=kind, pack_id=pack_id, item_id=item_id,
                send_mode=send_mode, fallback=fallback,
            )

    @Slot(str)
    def insertSticker(self, sticker_name):
        self.queueAttachment(sticker_name)

    @Slot(result=str)
    def loadMessageReactions(self):
        return self.window.ui_settings.value("chat_reactions", "{}")

    @Slot(str)
    def saveMessageReactions(self, value):
        self.window.ui_settings.setValue("chat_reactions", str(value or "{}"))

    @Slot(str)
    def setMessageReaction(self, payload):
        """Persist one donor-style reaction toggle in Jarvis chat storage."""
        try:
            data = json.loads(payload or "{}")
            message_id = str(data.get("message_id") or "")
            reaction = str(data.get("reaction") or "")
            if not message_id or not reaction:
                return
            self.window._run_network_operation(
                "message-reaction",
                lambda _data: None,
                lambda _error: ui_trace("chat.bridge.failed", operation="message-reaction"),
                params={"message_id": message_id},
                payload={"reaction": reaction},
            )
        except (TypeError, ValueError):
            ui_trace("chat.bridge.invalid_payload", operation="message-reaction")
            return

    @Slot(result=str)
    def loadPickerUsage(self):
        return str(self.window.ui_settings.value("chat_picker_usage", "{}") or "{}")

    @Slot(str)
    def savePickerUsage(self, value):
        self.window.ui_settings.setValue("chat_picker_usage", str(value or "{}"))

    @Slot(str)
    def recordChatPerformance(self, _payload):
        return None

    @Slot(str)
    def pinMessage(self, message_id):
        self.window._run_network_operation(
            "message-pin",
            lambda _data: None,
            lambda _error: ui_trace("chat.bridge.failed", operation="message-pin"),
            params={"message_id": str(message_id or "")},
        )

    @Slot(str)
    def unpinMessage(self, message_id):
        # Jarvis exposes one idempotent toggle endpoint at this stage.
        self.pinMessage(message_id)

    @Slot(str)
    def openAttachment(self, path):
        value = str(path or "").strip()
        if value.startswith("att_"):
            QDesktopServices.openUrl(QUrl(f"{API_ROOT}/api/media/{requests.utils.quote(value, safe='')}"))
            return
        candidate = Path(value).expanduser().resolve()
        if candidate.is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(candidate)))

    @Slot(str)
    def downloadAttachment(self, path):
        value = str(path or "").strip()
        if not value:
            return
        if not value.startswith("att_"):
            candidate = Path(value).expanduser().resolve()
            if not candidate.is_file():
                return
            target, _ = QFileDialog.getSaveFileName(
                self.window, "Сохранить вложение", candidate.name, "Все файлы (*.*)"
            )
            if not target:
                return
            try:
                with candidate.open("rb") as source, open(target, "wb") as destination:
                    destination.write(source.read())
            except OSError as error:
                QMessageBox.warning(
                    self.window, "Вложение", f"Не удалось сохранить файл:\n{error}"
                )
            return
        if value in self._media_download_pending:
            return
        self._media_download_pending.add(value)
        self._run_network_operation(
            "media-probe",
            lambda data: self._begin_media_download(value, data),
            lambda error: self._media_download_failed(value, error),
            params={
                "attachment_id": value,
                "fallback_name": Path(value).name or "attachment",
            },
        )

    def _begin_media_download(self, attachment_id, data):
        """Ask for a target path in the GUI thread, then stream in a worker."""

        if attachment_id not in self._media_download_pending:
            return
        filename = str((data or {}).get("filename") or Path(attachment_id).name)
        target, _ = QFileDialog.getSaveFileName(
            self.window, "Сохранить вложение", filename, "Все файлы (*.*)"
        )
        if not target:
            self._media_download_pending.discard(attachment_id)
            return
        self._run_network_operation(
            "media-download",
            lambda _result: self._media_download_pending.discard(attachment_id),
            lambda error: self._media_download_failed(attachment_id, error),
            params={"attachment_id": attachment_id, "target_path": target},
        )

    def _media_download_failed(self, attachment_id, error):
        self._media_download_pending.discard(attachment_id)
        QMessageBox.warning(
            self.window, "Вложение", f"Не удалось сохранить файл:\n{error}"
        )

    @Slot(str)
    def openVideoAttachment(self, path):
        value = str(path or "").strip()
        if value.startswith("att_"):
            source = QUrl(f"{API_ROOT}/api/media/{requests.utils.quote(value, safe='')}")
        else:
            candidate = Path(value).expanduser().resolve()
            if not candidate.is_file():
                return
            source = QUrl.fromLocalFile(str(candidate))
        dialog = NativeVideoDialog(source, self.window)
        dialog.setObjectName("jarvisNativeVideo")
        dialog.show()
        # Keep the dialog alive while Qt is playing the remote source. Closed
        # dialogs are removed by the destroyed signal.
        dialogs = getattr(self.window, "_video_dialogs", None)
        if dialogs is None:
            dialogs = set()
            self.window._video_dialogs = dialogs
        dialogs.add(dialog)
        dialog.destroyed.connect(lambda *_: dialogs.discard(dialog))
