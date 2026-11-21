"""Regression coverage for the Voice Runtime commands.yaml/path failure."""

from __future__ import annotations

import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from services.voice_runtime import VoiceRuntime
from services.voice_session_manager import VoiceSessionManager


class CommandsCatalogTests(unittest.TestCase):
    def test_missing_commands_file_is_non_fatal(self) -> None:
        import computer_control

        with tempfile.TemporaryDirectory() as directory:
            missing = Path(directory) / "missing" / "commands.yaml"
            self.assertEqual({}, computer_control._load_commands(missing))

    def test_frozen_style_layout_is_resolved(self) -> None:
        import computer_control

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            expected = root / "backend" / "voice_engine" / "commands.yaml"
            expected.parent.mkdir(parents=True)
            expected.write_text("open_browser:\n  - открой браузер\n", encoding="utf-8")
            with patch.object(computer_control, "BASE_DIR", str(root)):
                resolved = computer_control._resolve_commands_file()
            self.assertEqual(expected.resolve(), resolved.resolve())


class VoiceSequenceTests(unittest.TestCase):
    def _runtime(self) -> VoiceRuntime:
        runtime = VoiceRuntime(Path(__file__).resolve().parents[1])
        runtime._say_wav = Mock()
        runtime._smalltalk_wav_for = Mock(return_value=None)
        runtime._news_wav_for = Mock(return_value=None)
        runtime._response_router.route = Mock(
            return_value=SimpleNamespace(kind="conversation", intent=None)
        )
        return runtime

    def test_wake_then_question_reaches_conversation_without_confirmation_error(self) -> None:
        runtime = self._runtime()

        runtime._handle_transcript("джарвис")
        self.assertEqual("", runtime._extract_command("джарвис"))
        runtime._say_wav.assert_called_once_with("Да сэр.wav")
        self.assertGreater(runtime._follow_up_until, time.monotonic())

        runtime._handle_transcript("как дела")
        self.assertEqual(1, runtime._conversation_queue.qsize())
        self.assertNotIn("confirmation", runtime._last_error)
        self.assertFalse(runtime._last_error)

    def test_missing_command_module_does_not_abort_conversation(self) -> None:
        runtime = self._runtime()
        runtime._follow_up_until = time.monotonic() + 30

        with patch.dict(sys.modules, {"computer_control": None}):
            runtime._handle_transcript("как дела")

        self.assertEqual(1, runtime._conversation_queue.qsize())
        self.assertNotIn("confirmation", runtime._last_error)

    def test_dispatch_survives_handler_exception(self) -> None:
        runtime = self._runtime()
        runtime._handle_transcript = Mock(side_effect=RuntimeError("boom"))

        runtime._dispatch_transcript("тест")

        self.assertTrue(runtime._last_error.startswith("voice transcript:"))
        self.assertEqual("ошибка обработки", runtime._phase)

    def test_runtime_failure_ends_active_session(self) -> None:
        sessions = VoiceSessionManager()
        sessions.start(source="widget", chat_id="widget-chat")
        runtime = VoiceRuntime(Path(__file__).resolve().parents[1], voice_sessions=sessions)

        runtime._fail_runtime("voice runtime", RuntimeError("device gone"))

        self.assertFalse(sessions.status()["active"])
        self.assertIn("device gone", runtime._last_error)
        self.assertEqual("ошибка", runtime._phase)

    def test_conversation_turn_has_turn_id(self) -> None:
        runtime = self._runtime()
        runtime._follow_up_until = time.monotonic() + 30

        runtime._handle_transcript("как дела")

        self.assertIn("turn_id", runtime._last_turn_metrics)
        self.assertEqual(runtime._current_turn_id, runtime._last_turn_metrics["turn_id"])


if __name__ == "__main__":
    unittest.main()
