"""Voice 2.0: command services reachable from voice and text, with slot follow-ups.

End-to-end owner scenario: «Jarvis, напомни мне через 40 минут выключить
духовку» -> confirmation -> after 40 minutes Jarvis says it aloud.
"""

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

from services.command_bridge import CommandBridge
from services.reminder_service import ReminderService


class Clock:
    def __init__(self):
        self.now = datetime(2026, 11, 25, 18, 0, 0)

    def __call__(self):
        return self.now


class CommandBridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.clock = Clock()
        self.reminders = ReminderService(Path(self.tmp.name) / "reminders.json", clock=self.clock)
        self.bridge = CommandBridge([self.reminders])

    def tearDown(self):
        self.tmp.cleanup()

    def test_owner_scenario_oven_in_40_minutes_is_spoken(self):
        spoken = []
        self.reminders.add_notifier(lambda r: spoken.append(f"Сэр, напоминаю: {r.text}"))
        outcome = self.bridge.handle("напомни мне через 40 минут выключить духовку", chat_id="c1")
        self.assertEqual(outcome["status"], "done")
        self.assertIn("18:40", outcome["text"])
        self.assertIn("выключить духовку", outcome["text"])
        self.clock.now += timedelta(minutes=39)
        self.assertEqual(self.reminders.fire_due(), [])
        self.clock.now += timedelta(minutes=1)
        self.assertEqual(len(self.reminders.fire_due()), 1)
        self.assertEqual(spoken, ["Сэр, напоминаю: выключить духовку"])
        self.assertEqual(self.reminders.fire_due(), [])  # only once

    def test_words_for_numbers(self):
        outcome = self.bridge.handle("напомни через сорок минут выключить духовку", chat_id="c1")
        self.assertEqual(outcome["status"], "done")
        self.assertIn("18:40", outcome["text"])

    def test_missing_time_is_asked_and_next_answer_fills_it(self):
        first = self.bridge.handle("напомни мне выключить духовку", chat_id="c1")
        self.assertEqual(first["status"], "needs_slot")
        self.assertTrue(self.bridge.has_pending("c1"))
        self.assertFalse(self.bridge.has_pending("other"))
        second = self.bridge.handle("через 40 минут", chat_id="c1")
        self.assertEqual(second["status"], "done")
        self.assertEqual(len(self.reminders.pending()), 1)
        self.assertEqual(self.reminders.pending()[0].text, "выключить духовку")
        self.assertFalse(self.bridge.has_pending("c1"))

    def test_cancel_drops_pending_question(self):
        self.bridge.handle("напомни мне выключить духовку", chat_id="c1")
        outcome = self.bridge.handle("отмена", chat_id="c1")
        self.assertIn("отменил", outcome["text"])
        self.assertFalse(self.bridge.has_pending("c1"))
        self.assertEqual(self.reminders.pending(), [])

    def test_ordinary_conversation_is_not_claimed(self):
        self.assertIsNone(self.bridge.handle("как дела, Джарвис?", chat_id="c1"))
        self.assertFalse(self.bridge.claims("расскажи про чёрные дыры"))

    def test_failing_service_does_not_break_turn(self):
        broken = MagicMock()
        broken.parse.side_effect = RuntimeError("boom")
        bridge = CommandBridge([broken, self.reminders])
        self.assertEqual(bridge.handle("напомни через 5 минут позвонить", chat_id="c")["status"], "done")


class VoiceAndTextWiringTests(unittest.TestCase):
    def test_voice_runtime_speaks_command_result_and_announces(self):
        from services.voice_runtime import VoiceRuntime

        runtime = VoiceRuntime.__new__(VoiceRuntime)
        runtime._enabled = True
        runtime._current_turn_id = ""
        spoken, persisted = [], []
        runtime._speak_feedback = spoken.append
        runtime._persist_voice_assistant = persisted.append
        runtime._remember_conversation_turn = lambda *a, **k: None
        runtime._voice_chat_id = lambda: "voice-chat"
        fake = MagicMock()
        fake.handle.return_value = {"status": "done", "text": "Хорошо, сэр, напомню сегодня в 18:40: выключить духовку."}
        with patch("services.command_bridge.COMMANDS", fake):
            self.assertTrue(runtime._handle_command_services("напомни мне через 40 минут выключить духовку"))
        fake.handle.assert_called_once_with(
            "напомни мне через 40 минут выключить духовку", chat_id="voice-chat", channel="voice")
        self.assertEqual(spoken[-1], persisted[-1])
        runtime.announce("Сэр, напоминаю: выключить духовку")
        self.assertEqual(spoken[-1], "Сэр, напоминаю: выключить духовку")

    def test_text_planner_routes_reminder_to_command_service(self):
        from agents.planner_agent import Planner

        planner = Planner.__new__(Planner)
        fake = MagicMock()
        fake.claims.return_value = True
        with patch("services.command_bridge.COMMANDS", fake):
            steps = planner.create_plan("напомни мне через 40 минут выключить духовку")
        self.assertEqual(steps[0]["sysadmin_action"], "command_service")
        self.assertEqual(steps[0]["sysadmin_params"]["text"], "напомни мне через 40 минут выключить духовку")

    def test_sysadmin_executes_command_service(self):
        from services.sysadmin_service import SysadminService

        fake = MagicMock()
        fake.handle.return_value = {"status": "done", "text": "Хорошо, сэр."}
        with patch("services.command_bridge.COMMANDS", fake):
            reply = SysadminService().execute("command_service", {"text": "напомни", "chat_id": "text"})
        self.assertIn("Хорошо", str(getattr(reply, "message", reply)))


if __name__ == "__main__":
    unittest.main()
