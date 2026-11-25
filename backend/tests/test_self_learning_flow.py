"""Self-learning end to end: model draft (fenced JSON) -> saved card -> voice answer."""

from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from services.knowledge_search_service import KnowledgeSearchService
from services.self_learning_service import SelfLearningService

BACKEND = Path(__file__).resolve().parents[1]

FENCED = """Вот карточка:
```json
{"title": "Настройка гитары Ибанез", "category": "гитара",
 "summary": "Перед концертом проверить строй, анкер и высоту струн.",
 "content": "Перед концертом проверить строй, анкер и высоту струн.",
 "facts": [], "steps": ["Настроить строй", "Проверить анкер", "Выставить высоту"], "sources": [], "uncertainties": []}
```
Готово."""


class _FakeLLM:
    def __init__(self, reply):
        self.reply = reply

    async def chat(self, messages, system_prompt=None):
        return self.reply


class SelfLearningFlowTest(unittest.TestCase):
    def test_fenced_json_is_saved_and_answered_in_voice(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = SelfLearningService(Path(tmp), llm=_FakeLLM(FENCED))
            with mock.patch("knowledge.build_bible_catalog.main", lambda: None):
                result = asyncio.run(service.process("Запомни, как я готовлю гитару Ибанез к концерту"))
            self.assertEqual(result["created"], 1)
            self.assertTrue(service.source_path.is_file())

            search = KnowledgeSearchService(BACKEND)
            search.self_learning_path = service.source_path
            search.variant_state_path = Path(tmp) / "state.json"
            answer = search.answer("настройка гитары ибанез")
            self.assertEqual(answer["source"], "self_learning")
            self.assertTrue(answer["answer"].startswith("По вашим материалам"))
            self.assertEqual(len(answer["steps"]), 3)

    def test_garbage_reply_is_reported_not_saved(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = SelfLearningService(Path(tmp), llm=_FakeLLM("не могу"))
            with self.assertRaises(RuntimeError):
                asyncio.run(service.process("что-то"))
            self.assertFalse(service.source_path.exists())


if __name__ == "__main__":
    unittest.main()
