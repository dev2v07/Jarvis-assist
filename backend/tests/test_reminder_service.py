"""Reminders: parsing Russian time phrases, persistence, scheduler firing."""

from __future__ import annotations

import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from services.reminder_service import ReminderService, words_to_digits

NOW = datetime(2026, 11, 25, 10, 0)


class ReminderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.clock = [NOW]
        self.service = ReminderService(Path(self.tmp.name) / "r.json", clock=lambda: self.clock[0])

    def tearDown(self):
        self.tmp.cleanup()

    def say(self, text):
        match = self.service.parse(text)
        self.assertIsNotNone(match, text)
        return self.service.handle(match, chat_id="c")

    def test_relative_and_absolute_times(self):
        self.assertIn("сегодня в 10:20: проверить духовку", self.say("Джарвис, напомни через 20 минут проверить духовку")["text"])
        self.assertIn("сегодня в 10:25", self.say("напомни мне через двадцать пять минут выключить чайник")["text"])
        self.assertIn("завтра в 9:00: позвонить маме", self.say("напомни завтра в 9 позвонить маме")["text"])
        self.assertIn("сегодня в 19:30", self.say("напомни в 7:30 вечера забрать посылку")["text"])
        self.assertIn("сегодня в 11:00", self.say("напомни через час сделать перерыв")["text"])
        self.assertIn("завтра в 8:00", self.say("напомни в 8 утра про тренировку")["text"])

    def test_missing_time_or_text_asks_for_a_slot(self):
        first = self.say("напомни позвонить маме")
        self.assertEqual((first["status"], first["slot"]), ("needs_slot", "when"))
        match = self.service.parse("напомни позвонить маме")
        match.params["when"] = "через десять минут"
        self.assertIn("сегодня в 10:10: позвонить маме", self.service.handle(match)["text"])
        second = self.say("напомни через 5 минут")
        self.assertEqual((second["status"], second["slot"]), ("needs_slot", "what"))
        match = self.service.parse("напомни через 5 минут")
        match.params["what"] = "выключить плиту"
        self.assertIn("10:05: выключить плиту", self.service.handle(match)["text"])

    def test_list_cancel_and_persistence(self):
        self.say("напомни через 20 минут проверить духовку")
        self.say("напомни завтра в 9 позвонить маме")
        again = ReminderService(self.service.path, clock=lambda: NOW)
        self.assertEqual(len(again.pending()), 2)
        self.assertIn("проверить духовку", self.say("какие у меня напоминания")["text"])
        self.assertEqual(self.say("отмени напоминание про духовку")["text"], "Напоминание отменено.")
        self.assertEqual(len(self.service.pending()), 1)
        self.assertEqual(self.service.parse("удали все напоминания").risk, "state")

    def test_scheduler_fires_due_reminders_once(self):
        self.say("напомни через 20 минут проверить духовку")
        fired = []
        self.service.add_notifier(lambda r: fired.append(r.text))
        self.assertEqual(self.service.fire_due(), [])
        self.clock[0] = datetime(2026, 11, 25, 10, 21)
        self.service.fire_due()
        self.service.fire_due()
        self.assertEqual(fired, ["проверить духовку"])

    def test_not_a_reminder(self):
        for text in ("расскажи анекдот", "сколько время", "напоминает ли это тебе что-то"):
            self.assertIsNone(self.service.parse(text), text)

    def test_number_words(self):
        self.assertEqual(words_to_digits("через сорок пять минут"), "через 45 минут")


if __name__ == "__main__":
    unittest.main()
