"""Live step-by-step voice dialogue over library topics (the "грудка" scenario)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from services.guided_session_service import GuidedSessionService
from services.knowledge_search_service import KnowledgeSearchService

BACKEND = Path(__file__).resolve().parents[1]


class GuidedDialogueTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.search = KnowledgeSearchService(BACKEND)
        self.search.variant_state_path = Path(self.tmp.name) / "state.json"
        self.guided = GuidedSessionService()

    def tearDown(self):
        self.tmp.cleanup()

    def test_breast_scenario_offer_choose_and_walk_steps(self):
        ingredient = self.guided.ingredient_query("Джарвис, у меня есть грудка, что приготовить?")
        self.assertEqual(ingredient, "грудка")
        found = self.guided.match_recipes(ingredient, self.search.recipes())
        titles = [item["topic"] for item in found]
        self.assertIn("Куриная грудка на сковороде", titles)
        self.assertGreaterEqual(len(found), 2)
        self.guided.offer("chat", found)
        chosen = self.guided.choose("chat", "давай курицу в сливочном соусе")
        self.assertEqual(chosen["topic"], "Курица в сливочном соусе")
        self.assertIn("давай сделаем", chosen["answer"])
        self.guided.remember("chat", chosen, chosen)

        first = self.guided.handle("chat", "хорошо давай сделаем, что надо сначала?")
        self.assertIn("Понадобится", first)
        self.assertIn("Сначала", first)
        self.assertIn("поперёк волокон", first)
        second = self.guided.handle("chat", "готово")
        self.assertIn("Шаг 2", second)
        self.assertEqual(self.guided.handle("chat", "повтори"), second)
        self.assertIn("Сначала", self.guided.handle("chat", "назад"))
        self.assertIn("Шаг 1 из", self.guided.handle("chat", "какой шаг"))
        for _ in range(10):
            last = self.guided.handle("chat", "дальше")
            if self.guided.get("chat") is None:
                break
        self.assertIn("Всё готово", last)

    def test_free_question_gets_topic_context_not_a_canned_reply(self):
        recipe = next(r for r in self.search.recipes() if r["topic"] == "Куриная грудка на сковороде")
        self.guided.remember("chat", recipe, recipe)
        self.guided.handle("chat", "давай по шагам")
        self.assertIsNone(self.guided.handle("chat", "а почему резать поперёк волокон?"))
        prompt = self.guided.context_prompt("chat")
        self.assertIn("Куриная грудка на сковороде", prompt)
        self.assertIn("шаг 1", prompt)

    def test_library_answer_carries_steps_and_short_joke_has_none(self):
        answer = self.search.answer("рецепт борща")
        self.assertTrue(answer["steps"])
        self.guided.remember("a", answer, answer)
        self.assertIn("Сначала", self.guided.handle("a", "давай"))
        joke = self.search.answer("расскажи анекдот")
        self.guided.remember("b", joke, joke)
        self.assertIsNone(self.guided.handle("b", "дальше"))

    def test_no_session_means_no_hijack(self):
        self.assertIsNone(self.guided.handle("nobody", "дальше"))
        self.assertIsNone(self.guided.ingredient_query("расскажи про процессоры"))

    def test_stop_ends_session(self):
        recipe = self.search.recipes()[0]
        self.guided.remember("chat", recipe, recipe)
        self.assertIn("закончили", self.guided.handle("chat", "хватит"))
        self.assertIsNone(self.guided.get("chat"))


if __name__ == "__main__":
    unittest.main()
