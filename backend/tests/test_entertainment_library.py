"""Knowledge Library: jokes, folk tales and recipes (Voice Mode only)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from services.knowledge_search_service import KnowledgeSearchService

BACKEND = Path(__file__).resolve().parents[1]


class EntertainmentLibraryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.service = KnowledgeSearchService(BACKEND)
        # Never touch the real rotation state from tests.
        self.service.variant_state_path = Path(self.tmp.name) / "state.json"
        self.service.legacy_variant_state_path = Path(self.tmp.name) / "legacy.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_joke_request_returns_real_joke_and_rotates(self):
        seen = set()
        for _ in range(8):
            answer = self.service.answer("расскажи анекдот")
            self.assertEqual(answer["source"], "entertainment")
            self.assertTrue(answer["id"].startswith("entertainment:anecdote:"))
            self.assertGreater(len(answer["answer"]), 40)
            seen.add(answer["id"])
        self.assertGreaterEqual(len(seen), 5, "jokes must not cycle through only a few")

    def test_specific_tale_and_recipes(self):
        self.assertEqual(self.service.answer("расскажи сказку колобок")["id"], "entertainment:tale:01")
        self.assertTrue(self.service.answer("расскажи сказку")["id"].startswith("entertainment:tale:"))
        self.assertIn("свёкл", self.service.answer("рецепт борща")["answer"])
        self.assertIn("Шарлотка", self.service.answer("как испечь шарлотку")["answer"])

    def test_everything_has_sources_and_verified_status(self):
        catalog = self.service._read(self.service.entertainment_path, {})
        for item in catalog["items"]:
            self.assertEqual(item["status"], "VERIFIED")
            self.assertTrue(item["sources"])

    def test_text_chat_does_not_use_the_library(self):
        source = (BACKEND / "api" / "routers" / "chat.py").read_text(encoding="utf-8")
        self.assertNotIn("KnowledgeSearchService", source)
        self.assertNotIn("knowledge_search", source)


if __name__ == "__main__":
    unittest.main()
