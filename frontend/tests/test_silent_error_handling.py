"""JAR-FE-03: no silent network failures in the desktop frontend."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

from PySide6.QtWidgets import QWidget

from frontend.api_errors import ApiFailure
from frontend.jarvis_ui import JarvisUI

FRONTEND = Path(__file__).resolve().parents[1]
SOURCE = (
    (FRONTEND / "jarvis_ui.py").read_text(encoding="utf-8")
    + "\n"
    + (FRONTEND / "features" / "chat" / "controller.py").read_text(encoding="utf-8")
    + "\n"
    + (FRONTEND / "features" / "chat" / "sessions.py").read_text(encoding="utf-8")
)
MODULE_SOURCES = "\n".join(
    path.read_text(encoding="utf-8")
    for path in (FRONTEND / "features").rglob("*.py")
)
CHAT_HTML = (FRONTEND / "assets" / "CHAT" / "chat.html").read_text(encoding="utf-8")


class _SessionFailureProbe(QWidget):
    _run_session_operation = JarvisUI._run_session_operation
    _notify_operation_failure = JarvisUI._notify_operation_failure
    _SESSION_OPERATION_LABELS = JarvisUI._SESSION_OPERATION_LABELS

    def __init__(self):
        super().__init__()
        self._session_ops_pending = set()
        self.requests = []
        self.notices = []

    def _run_network_operation(self, operation, callback, error_callback, **kwargs):
        self.requests.append((operation, callback, error_callback, kwargs))

    def show_chat_notice(self, title, text, error=False):
        self.notices.append((title, text, error))


class PythonSilentErrorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def test_network_try_blocks_do_not_end_in_pass(self):
        tree = ast.parse(SOURCE)
        offenders = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Try):
                continue
            calls_requests = any(
                isinstance(call, ast.Call)
                and isinstance(call.func, ast.Attribute)
                and isinstance(call.func.value, ast.Name)
                and call.func.value.id == "requests"
                for stmt in node.body
                for call in ast.walk(stmt)
            )
            if not calls_requests:
                continue
            for handler in node.handlers:
                if all(isinstance(item, ast.Pass) for item in handler.body):
                    offenders.append(handler.lineno)
        self.assertEqual(offenders, [])

    def test_session_failure_notifies_the_user(self):
        probe = _SessionFailureProbe()

        probe._run_session_operation("session-rename", "chat-1")
        _operation, _success, _error, kwargs = probe.requests[0]
        kwargs["failure_callback"](
            ApiFailure(kind="http", status=500, user_message="Backend недоступен", technical="")
        )

        self.assertEqual(len(probe.notices), 1)
        title, text, error = probe.notices[0]
        self.assertEqual(title, "Действие не выполнено")
        self.assertIn("переименовать чат", text)
        self.assertIn("Backend недоступен", text)
        self.assertTrue(error)

    def test_failure_notice_hides_technical_detail(self):
        probe = _SessionFailureProbe()
        failure = ApiFailure(
            kind="connection",
            status=None,
            user_message="Backend не отвечает",
            technical="POST http://127.0.0.1:8000/x?appid=SECRET Bearer sk-TOKEN",
        )

        probe._notify_operation_failure("session-delete", failure)

        text = probe.notices[0][1]
        self.assertIn("Backend не отвечает", text)
        for secret in ("SECRET", "sk-TOKEN", "127.0.0.1", "Bearer"):
            self.assertNotIn(secret, text)

    def test_rename_failure_restores_the_old_title(self):
        body = SOURCE.split("def rename_chat(", 1)[1].split("def clear_chat_history", 1)[0]
        self.assertIn("previous_title", body)
        self.assertIn("widget.label.setText(previous_title)", body)
        self.assertIn("on_failure=restore_title", body)

    def test_pin_keeps_the_409_notice_and_covers_other_errors(self):
        body = SOURCE.split("def pin_chat(", 1)[1].split("def show_chat_notice", 1)[0]
        self.assertIn("== 409", body)
        self.assertIn("_notify_operation_failure(\"session-pin\", failure)", body)

    def test_background_failures_are_traced(self):
        for marker in (
            "runtime_delta.unavailable",
            "voice.status.failed",
            "hardware.settings.sync_failed",
            "shutdown.voice_stop.failed",
            "chat.bridge.failed",
            "chat.cancel.failed",
            "voice.idle_stop.failed",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, SOURCE + MODULE_SOURCES)

    def test_cancel_failure_is_visible(self):
        body = SOURCE.split("def cancel_chat_request(", 1)[1].split("@Slot(object)", 1)[0]
        self.assertIn("Не удалось остановить ответ", body)
        self.assertIn("chat.cancel.failed", body)


class ChatHtmlSilentErrorTests(unittest.TestCase):
    def test_no_empty_network_catch(self):
        self.assertNotIn(".catch(() => {})", CHAT_HTML)
        self.assertNotIn("catch (error) {}", CHAT_HTML)
        self.assertNotIn("catch {}", CHAT_HTML)

    def test_shared_json_helper_checks_status(self):
        self.assertIn("async function readChatJson(response, operation)", CHAT_HTML)
        self.assertIn("if (!response.ok) throw new Error", CHAT_HTML)

    def test_reaction_failure_is_reported(self):
        body = CHAT_HTML.split("function setMessageReaction(", 1)[1].split("const standardEmojis", 1)[0]
        self.assertIn("reaction HTTP", body)
        self.assertIn("Не удалось сохранить реакцию", body)
        self.assertIn("logChatError('setMessageReaction'", body)

    def test_history_load_checks_http_and_reports_once(self):
        body = CHAT_HTML.split("async function loadOlderMessages(", 1)[1].split(
            "function loadMessages(", 1
        )[0]
        self.assertIn("readChatJson(response, 'older messages')", body)
        self.assertIn("Не удалось загрузить историю", body)
        self.assertIn("historyLoadErrorShown", body)

    def test_polling_logs_without_notification_spam(self):
        for name, end in (
            ("async function pollNewMessages(", "async function pollActiveMessages("),
            ("async function pollActiveMessages(", "function startPolling("),
        ):
            body = CHAT_HTML.split(name, 1)[1].split(end, 1)[0]
            self.assertIn("logChatError(", body)
            self.assertNotIn("showNotification(", body)

    def test_delete_and_pin_report_errors(self):
        self.assertIn("Не удалось удалить сообщение", CHAT_HTML)
        self.assertIn("Не удалось закрепить сообщение", CHAT_HTML)
        self.assertIn("Не удалось снять закрепление", CHAT_HTML)

    def test_background_asset_failures_are_logged(self):
        for marker in (
            "logChatError('stickersManifest'",
            "logChatError('emojiAnimation'",
            "logChatError('hydrateReactions'",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, CHAT_HTML)


if __name__ == "__main__":
    unittest.main()
