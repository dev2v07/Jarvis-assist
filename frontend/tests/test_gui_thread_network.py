"""GUI-thread isolation for chat/voice/session network operations.

The tests exercise the real worker/bridge with fake HTTP responses.  They prove
that requests run off the GUI thread, results arrive through queued signals,
duplicate clicks are rejected and stale sessions are removed safely.
"""

from __future__ import annotations

import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import requests
from PySide6.QtCore import Qt, QThread, QTimer
from PySide6.QtWidgets import QApplication, QListWidget, QListWidgetItem, QWidget

from frontend.jarvis_ui import JarvisUI, NetworkOperationWorker

FRONTEND_DIR = Path(__file__).resolve().parents[1]
SOURCE = (
    (FRONTEND_DIR / "jarvis_ui.py").read_text(encoding="utf-8")
    + "\n"
    + (FRONTEND_DIR / "features" / "chat" / "bridge.py").read_text(encoding="utf-8")
    + "\n"
    + (FRONTEND_DIR / "features" / "chat" / "sessions.py").read_text(encoding="utf-8")
    + "\n"
    + (FRONTEND_DIR / "features" / "voice" / "controller.py").read_text(encoding="utf-8")
)
LIFECYCLE_SOURCE = (FRONTEND_DIR / "features" / "window" / "lifecycle.py").read_text(encoding="utf-8")
SESSIONS_SOURCE = (FRONTEND_DIR / "features" / "chat" / "sessions.py").read_text(encoding="utf-8")


class _FakeResponse:
    def __init__(self, status_code: int = 200, payload=None):
        self.status_code = status_code
        self._payload = {"ok": True} if payload is None else payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}", response=self)

    def json(self):
        return self._payload


class _StreamResponse:
    status_code = 200
    headers = {"Content-Disposition": "attachment; filename*=UTF-8''file.bin"}

    def __init__(self, chunks=(b"abc", b"def")):
        self._chunks = chunks
        self.closed = False

    def raise_for_status(self) -> None:
        return None

    def iter_content(self, chunk_size):
        for chunk in self._chunks:
            yield chunk

    def close(self) -> None:
        self.closed = True


class _Probe(QWidget):
    """Minimal host for the shared network helpers."""

    _run_network_operation = JarvisUI._run_network_operation
    _network_operation_finished = JarvisUI._network_operation_finished
    _run_session_operation = JarvisUI._run_session_operation
    _remove_chat_item = JarvisUI._remove_chat_item

    def __init__(self):
        super().__init__()
        self._network_jobs = []
        self._session_ops_pending = set()
        self._closing_after_jobs = False
        self.closed = []
        self.chats_list = QListWidget()
        self.pinned_chats_list = QListWidget()

    def close(self) -> None:
        self.closed.append(True)


def _wait_for(app, predicate, timeout: float = 3.0) -> None:
    deadline = time.monotonic() + timeout
    while not predicate() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.005)
    app.processEvents()


class GuiThreadIsolationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_session_operation_runs_outside_gui_thread(self) -> None:
        probe = _Probe()
        events = []
        thread_names = []

        def fake_post(url, **kwargs):
            thread_names.append(threading.current_thread().name)
            time.sleep(0.15)
            return _FakeResponse(200, {"id": "chat-1"})

        with patch("app.network.requests.post", side_effect=fake_post):
            started = time.monotonic()
            accepted = probe._run_session_operation(
                "session-pin",
                "chat-1",
                on_success=lambda data: events.append(
                    (data, QThread.currentThread() == self.app.thread())
                ),
            )
            elapsed = time.monotonic() - started
            self.assertTrue(accepted)
            self.assertLess(elapsed, 0.1)
            _wait_for(self.app, lambda: bool(events) and not probe._network_jobs)

        self.assertEqual(len(events), 1)
        self.assertTrue(events[0][1])
        self.assertIn("jarvis-network", thread_names[0])
        probe.deleteLater()

    def test_duplicate_destructive_click_is_rejected(self) -> None:
        probe = _Probe()
        calls = []

        def slow_post(url, **kwargs):
            calls.append(url)
            time.sleep(0.2)
            return _FakeResponse(200, {})

        with patch("app.network.requests.post", side_effect=slow_post):
            first = probe._run_session_operation("session-pin", "chat-1")
            second = probe._run_session_operation("session-pin", "chat-1")
            self.assertTrue(first)
            self.assertFalse(second)
            _wait_for(self.app, lambda: not probe._network_jobs)

        self.assertEqual(len(calls), 1)
        probe.deleteLater()

    def test_other_sessions_are_not_blocked(self) -> None:
        probe = _Probe()
        calls = []

        def slow_post(url, **kwargs):
            calls.append(url)
            time.sleep(0.1)
            return _FakeResponse(200, {})

        with patch("app.network.requests.post", side_effect=slow_post):
            self.assertTrue(probe._run_session_operation("session-pin", "chat-1"))
            self.assertTrue(probe._run_session_operation("session-pin", "chat-2"))
            _wait_for(self.app, lambda: len(calls) == 2 and not probe._network_jobs)

        self.assertEqual(len(calls), 2)
        probe.deleteLater()

    def test_failure_callback_receives_classified_status(self) -> None:
        probe = _Probe()
        failures = []
        successes = []

        with patch(
            "app.network.requests.post",
            return_value=_FakeResponse(409, {"detail": "limit"}),
        ):
            probe._run_session_operation(
                "session-pin",
                "chat-1",
                on_success=successes.append,
                on_failure=failures.append,
            )
            _wait_for(self.app, lambda: not probe._network_jobs)

        self.assertEqual(successes, [])
        self.assertEqual(len(failures), 1)
        self.assertEqual(failures[0].kind, "http")
        self.assertEqual(failures[0].status, 409)
        probe.deleteLater()

    def test_stale_session_removal_is_safe(self) -> None:
        probe = _Probe()
        item = QListWidgetItem()
        item.setData(Qt.ItemDataRole.UserRole, "chat-1")
        probe.chats_list.addItem(item)

        probe._remove_chat_item("chat-1")
        probe._remove_chat_item("chat-1")

        self.assertEqual(probe.chats_list.count(), 0)
        probe.deleteLater()

    def test_deferred_close_runs_after_active_job_finishes(self) -> None:
        probe = _Probe()
        probe._closing_after_jobs = True

        def slow_post(url, **kwargs):
            time.sleep(0.15)
            return _FakeResponse(200, {})

        with patch("app.network.requests.post", side_effect=slow_post):
            probe._run_session_operation("session-pin", "chat-1")
            self.assertEqual(probe.closed, [])
            _wait_for(self.app, lambda: bool(probe.closed))

        self.assertEqual(probe.closed, [True])
        probe.deleteLater()


class WorkerOperationRoutingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    CASES = (
        ("session-pin", {"chat_id": "c1"}, None, "post", "/chat/sessions/c1/pin", 4),
        ("session-clear", {"chat_id": "c1"}, None, "delete", "/chat/sessions/c1/messages", 4),
        ("session-delete", {"chat_id": "c1"}, None, "delete", "/chat/sessions/c1", 4),
        ("session-archive", {"chat_id": "c1"}, None, "post", "/chat/sessions/c1/archive", 4),
        ("message-pin", {"message_id": "m1"}, None, "post", "/chat/messages/m1/pin", 3),
        ("voice-stop", None, None, "post", "/voice/stop", 4),
        ("voice-status", None, None, "get", "/voice/status", 3),
    )

    def test_moved_operations_keep_their_http_contract(self) -> None:
        for operation, params, payload, method, suffix, timeout in self.CASES:
            with self.subTest(operation=operation):
                calls = []

                def recorder(url, **kwargs):
                    calls.append((url, kwargs))
                    return _FakeResponse(200, {})

                with patch(f"app.network.requests.{method}", side_effect=recorder):
                    NetworkOperationWorker(operation, payload=payload, params=params).run()

                self.assertEqual(len(calls), 1)
                url, kwargs = calls[0]
                self.assertTrue(url.endswith(suffix), url)
                self.assertEqual(kwargs["timeout"], timeout)

    def test_mutation_operations_send_expected_payload(self) -> None:
        cases = (
            ("session-rename", {"chat_id": "c1", "title": "New"}, None, "patch", "/chat/sessions/c1", {"title": "New"}),
            ("message-reaction", {"message_id": "m1"}, {"reaction": "ok"}, "post", "/chat/messages/m1/reaction", {"reaction": "ok", "actor": "user"}),
            ("voice-microphone", None, {"enabled": False}, "post", "/voice/microphone", {"enabled": False}),
            ("hardware-settings", None, {"audio_input_device": -1}, "post", "/hardware/settings", {"audio_input_device": -1}),
            ("voice-model", None, {"model_id": "fish_jarvis"}, "post", "/voice/model", {"model_id": "fish_jarvis"}),
        )
        for operation, params, payload, method, suffix, expected_json in cases:
            with self.subTest(operation=operation):
                calls = []

                def recorder(url, **kwargs):
                    calls.append((url, kwargs))
                    return _FakeResponse(200, {})

                with patch(f"app.network.requests.{method}", side_effect=recorder):
                    NetworkOperationWorker(operation, payload=payload, params=params).run()

                url, kwargs = calls[0]
                self.assertTrue(url.endswith(suffix), url)
                self.assertEqual(kwargs.get("json"), expected_json)


class MediaTransferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_probe_reports_server_filename(self) -> None:
        results = []
        worker = NetworkOperationWorker(
            "media-probe",
            params={"attachment_id": "att_1", "fallback_name": "fallback.bin"},
        )
        worker.finished.connect(results.append)
        with patch("app.network.requests.get", return_value=_StreamResponse()):
            worker.run()

        self.assertEqual(results, [{"filename": "file.bin"}])

    def test_download_writes_stream_to_target(self) -> None:
        results = []
        with tempfile.TemporaryDirectory(prefix="jarvis-media-") as temp:
            target = Path(temp) / "saved.bin"
            worker = NetworkOperationWorker(
                "media-download",
                params={"attachment_id": "att_1", "target_path": str(target)},
            )
            worker.finished.connect(results.append)
            with patch("app.network.requests.get", return_value=_StreamResponse()):
                worker.run()

            self.assertEqual(target.read_bytes(), b"abcdef")
        self.assertEqual(results[0]["bytes"], 6)


class HandlerSourceContractTests(unittest.TestCase):
    def _method(self, name: str) -> str:
        return SOURCE.split(f"def {name}(", 1)[1].split("\n    def ", 1)[0]

    MOVED = {
        "_toggle_microphone_from_sidebar": "_run_network_operation",
        "_toggle_voice_runtime": "voice-start",
        "_initialize_voice_idle": "voice-stop",
        "_ensure_voice_chat_session": "session-create",
        "toggle_voice_chat_from_composer": "voice-status",
        "apply_hardware_settings": "hardware-settings",
        "apply_voice_model_setting": "voice-model",
        "sync_voice_model": "voice-model",
        "pin_chat": "session-pin",
        "rename_chat": "session-rename",
        "clear_chat_history": "session-clear",
        "delete_chat": "_request_chat_deletion",
        "archive_chat": "session-archive",
        "downloadAttachment": "media-probe",
    }

    def test_moved_handlers_do_not_call_requests_directly(self) -> None:
        for name, marker in self.MOVED.items():
            with self.subTest(handler=name):
                body = self._method(name)
                self.assertNotIn("requests.", body)
                self.assertIn(marker, body)
        self.assertIn("session-delete", self._method("_delete_chat_now"))

    def test_webchannel_reaction_and_pin_use_the_bridge(self) -> None:
        for name in ("setMessageReaction", "pinMessage"):
            with self.subTest(handler=name):
                body = self._method(name)
                self.assertNotIn("requests.", body)
                self.assertIn("_run_network_operation", body)

    def test_shutdown_voice_stop_stays_synchronous(self) -> None:
        close_body = LIFECYCLE_SOURCE.split("def _shutdown_application", 1)[1].split(
            "def _quit_from_tray", 1
        )[0]
        self.assertIn('requests.post(f"{API_ROOT}/voice/stop", timeout=2)', close_body)


if __name__ == "__main__":
    unittest.main()
