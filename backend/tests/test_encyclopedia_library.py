"""Encyclopedia cards (rewritten legacy topics with checked sources)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from services.guided_session_service import GuidedSessionService
from services.knowledge_search_service import KnowledgeSearchService

BACKEND = Path(__file__).resolve().parents[1]


class EncyclopediaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.search = KnowledgeSearchService(BACKEND)
        self.search.variant_state_path = Path(self.tmp.name) / "state.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_questions_reach_the_right_card(self):
        expected = {
            "что такое производная": "enc:0290",
            "джарвис расскажи про чёрные дыры": "enc:0188",
            "что такое медиана": "enc:0297",
            "как работает транзистор": "enc:0176",
        }
        for question, card in expected.items():
            with self.subTest(question=question):
                self.assertEqual(self.search.answer(question)["id"], card)

    def test_every_served_card_has_checked_sources_and_a_follow_up(self):
        catalog = self.search._read(self.search.encyclopedia_path, {})
        self.assertGreaterEqual(len(catalog["items"]), 50)
        served = [item for item in catalog["items"] if item["status"] != "RETIRED"]
        self.assertTrue(all(not i["answer"] for i in catalog["items"] if i["status"] == "RETIRED"))
        for item in served:
            self.assertEqual(item["status"], "VERIFIED", item["id"])
            self.assertTrue(item["sources"], item["id"])
            self.assertTrue(item["answer"].endswith("?"), item["id"])

    def test_story_is_told_in_parts(self):
        answer = self.search.answer("расскажи историю последний дракон")
        self.assertTrue(answer["story"])
        guided = GuidedSessionService()
        guided.remember("c", answer, answer)
        second = guided.handle("c", "да")
        self.assertTrue(second.endswith("Продолжить?"))
        guided.handle("c", "дальше")
        self.assertIn("сказке конец", guided.handle("c", "продолжай"))

    def test_replaced_legacy_topics_are_hidden(self):
        results = self.search.search("что такое производная", 100)
        self.assertFalse([r for r in results if r.get("id") == "offline_0290_topic_0290"])

    def test_card_with_steps_can_be_walked_and_details_reach_context(self):
        answer = self.search.answer("что такое производная")
        guided = GuidedSessionService()
        guided.remember("c", answer, answer)
        self.assertIn("Сначала", guided.handle("c", "давай по шагам"))
        self.assertIn("2x", guided.context_prompt("c"))


if __name__ == "__main__":
    unittest.main()
