"""Time/date questions are answered instantly and never hijacked by a pending dialogue."""

from __future__ import annotations

import unittest
from datetime import datetime

from services.clock_answers import answer
from services.conversation_resolver import ConversationResolver


class ClockTest(unittest.TestCase):
    now = datetime(2026, 11, 24, 22, 1)

    def test_time_and_date(self):
        self.assertEqual(answer("сколько время", self.now), "Сейчас 22 часа 1 минута, сэр.")
        self.assertEqual(answer("Джарвис, который час?", self.now), "Сейчас 22 часа 1 минута, сэр.")
        self.assertIn("вторник, 24 ноября 2026 года", answer("какое сегодня число", self.now))
        self.assertIsNone(answer("почему время идет вперед", self.now))
        self.assertIsNone(answer("расскажи анекдот", self.now))


class PendingDialogueTest(unittest.TestCase):
    history = [{"role": "assistant", "content": "Привет, сэр. Чем займёмся?"}]

    def test_new_question_is_not_taken_as_answer(self):
        self.assertIsNone(ConversationResolver.resolve("сколько время", self.history))
        self.assertIsNone(ConversationResolver.resolve("открой телеграм", self.history))

    def test_real_answer_still_continues_dialogue(self):
        reply = ConversationResolver.resolve("давай поработаем над проектом", self.history)
        self.assertEqual(reply["pending_kind"], "plans")


if __name__ == "__main__":
    unittest.main()
