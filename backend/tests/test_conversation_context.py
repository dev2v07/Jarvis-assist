"""Voice 2.0 stage 2: one conversation memory for every model."""

import tempfile
import unittest
from pathlib import Path

from services.conversation_context import RECENT_WINDOW, SUMMARY_TRIGGER, ConversationContext


class _Store:
    def __init__(self, count):
        self.messages = [
            {"id": f"m{i}", "role": "user" if i % 2 == 0 else "assistant",
             "content": "Я разрабатываю Jarvis Browser" if i == 0 else f"реплика {i}"}
            for i in range(count)
        ]

    def list_messages(self, chat_id, limit=100, latest=False, **_):
        return self.messages[-limit:]


class ConversationContextTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.context = ConversationContext(Path(self.tmp.name) / "ctx.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_facts_from_owner_examples(self):
        self.context.observe_user("Меня зовут Данил, я пишу музыку в Cubase.")
        self.context.observe_user("Кстати, я разрабатываю Jarvis Browser.")
        block = self.context.prompt_block("chat")
        self.assertIn("Меня зовут Данил", block)
        self.assertIn("Cubase", block)
        self.assertIn("Jarvis Browser", block)

    def test_ordinary_question_adds_no_facts(self):
        self.assertEqual(self.context.observe_user("Как ускорить его работу?"), {})
        self.assertEqual(self.context.prompt_block("chat"), "")

    def test_newer_name_replaces_older(self):
        self.context.observe_user("Меня зовут Данил")
        self.context.observe_user("Меня зовут Даниил")
        facts = self.context.facts()
        self.assertEqual(len([f for f in facts if "зовут" in f]), 1)
        self.assertIn("Даниил", facts[-1])

    def test_facts_survive_restart(self):
        self.context.observe_user("Меня зовут Данил")
        again = ConversationContext(self.context.path)
        self.assertIn("Меня зовут Данил", again.prompt_block("x"))

    def test_older_messages_are_summarized_once(self):
        store = _Store(RECENT_WINDOW + SUMMARY_TRIGGER + 2)
        calls = []

        def summarize(previous, transcript):
            calls.append(transcript)
            return "Пользователь разрабатывает Jarvis Browser и спрашивал об ускорении."

        self.assertTrue(self.context.summarize_now("chat", store, summarize))
        self.assertIn("Jarvis Browser", calls[0])
        self.assertIn("Jarvis Browser", self.context.prompt_block("chat"))
        # Nothing new since the last summary -> no second model call.
        self.assertFalse(self.context.summarize_now("chat", store, summarize))
        self.assertEqual(len(calls), 1)

    def test_short_chat_is_not_summarized(self):
        store = _Store(RECENT_WINDOW + 3)
        self.assertFalse(self.context.summarize_now("chat", store, lambda p, t: "x"))

    def test_summary_failure_is_contained(self):
        store = _Store(RECENT_WINDOW + SUMMARY_TRIGGER + 2)

        def broken(previous, transcript):
            raise RuntimeError("model offline")

        self.context._summarize_safely("chat", store, broken)  # must not raise
        self.assertEqual(self.context.summary("chat"), "")
        self.assertNotIn("chat", self.context._busy)


if __name__ == "__main__":
    unittest.main()
