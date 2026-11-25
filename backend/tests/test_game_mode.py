from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from agents.game_coach_agent import GameCoachAgent
from agents.planner_agent import Planner
from services.chat_store import ChatStore


class _Bus:
    def __init__(self):
        self.sent = []
        self.registered = []

    def register_agent(self, name):
        self.registered.append(name)

    async def send(self, target, message):
        self.sent.append((target, message))


class GamePlannerTests(unittest.TestCase):
    def test_game_mode_plan_routes_to_game_coach(self):
        planner = Planner(_Bus())

        steps = planner.create_plan("Как играть в CS2?", "game")

        self.assertEqual(len(steps), 1)
        self.assertEqual(steps[0]["route"], "game")

    def test_planner_forwards_game_mode_to_executor(self):
        bus = _Bus()
        planner = Planner(bus)
        planner.publish_runtime_event = lambda *args, **kwargs: None

        asyncio.run(planner.handle_message({
            "type": "create_plan",
            "payload": {
                "goal": "Как играть в CS2?",
                "id": "msg-1",
                "mode": "game",
                "history": [],
            },
        }))

        target, message = bus.sent[0]
        self.assertEqual(target, "executor")
        self.assertEqual(message["payload"]["mode"], "game")
        self.assertEqual(message["payload"]["steps"][0]["route"], "game")


class GameCoachAgentTests(unittest.TestCase):
    def _run_agent(self, payload, fake_chat):
        bus = _Bus()
        agent = GameCoachAgent(bus)
        with patch(
            "agents.game_coach_agent.llm_service.chat",
            new=AsyncMock(side_effect=fake_chat),
        ):
            asyncio.run(agent.handle_message({"type": "tool_request", "payload": payload}))
        return bus

    def test_agent_uses_game_context_and_history(self):
        seen = {}

        async def fake_chat(messages, system_prompt=None):
            seen["messages"] = messages
            seen["system_prompt"] = system_prompt
            return "Играй за CT и держи линию."

        bus = self._run_agent(
            {
                "original_msg_id": "msg-1",
                "step": "Какая тактика?",
                "goal": "Тактика",
                "history": [
                    {"role": "user", "content": "Я играю за CT"},
                    {"role": "assistant", "content": "Хорошо"},
                ],
                "custom_instructions": "Активная игра: Counter-Strike 2.",
                "chat_system_prompt": "Отвечай кратко.",
            },
            fake_chat,
        )

        self.assertIn("Counter-Strike 2", seen["system_prompt"])
        self.assertIn("Отвечай кратко", seen["system_prompt"])
        self.assertEqual(seen["messages"][-1]["content"], "Какая тактика?")
        self.assertEqual(seen["messages"][0]["content"], "Я играю за CT")
        self.assertEqual(bus.sent[0][1]["payload"]["result"], "Играй за CT и держи линию.")

    def test_agent_supports_free_dialogue_without_game(self):
        async def fake_chat(messages, system_prompt=None):
            return "Привет! В какую игру играем?"

        bus = self._run_agent(
            {
                "original_msg_id": "msg-2",
                "step": "Привет",
                "goal": "Привет",
                "history": [],
                "custom_instructions": "Активная игра: не выбрана.",
            },
            fake_chat,
        )

        self.assertEqual(bus.sent[0][1]["payload"]["result"], "Привет! В какую игру играем?")

    def test_llm_error_is_user_safe(self):
        async def failing_chat(messages, system_prompt=None):
            raise RuntimeError("http://127.0.0.1:8000 failed Bearer sk-SECRET")

        bus = self._run_agent(
            {
                "original_msg_id": "msg-3",
                "step": "Совет",
                "goal": "Совет",
                "custom_instructions": "Активная игра: Dota 2.",
            },
            failing_chat,
        )

        # A provider failure ends the turn as a failure (tool_failed ->
        # request_failed), not as a stored pseudo-answer.
        self.assertEqual(bus.sent[0][1]["type"], "tool_failed")
        result = bus.sent[0][1]["payload"]["error"]
        self.assertIn("Не удалось получить ответ", result)
        for secret in ("127.0.0.1", "Bearer", "sk-SECRET"):
            self.assertNotIn(secret, result)


class GameSessionStorageTests(unittest.TestCase):
    def test_game_session_is_separate_from_normal_chat(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
            store = ChatStore(Path(temp_dir) / "state.db")
            normal = store.create_session("Обычный чат")
            game = store.create_session("GAME COACH")
            store.set_session_mode(game["id"], "GAME")
            store.add_message(chat_id=normal["id"], role="user", content="обычное")
            store.add_message(chat_id=game["id"], role="user", content="игровое")

            self.assertEqual(store.get_session_mode(game["id"]), "GAME")
            self.assertIsNone(store.get_session_mode(normal["id"]))
            self.assertEqual(
                [row["content"] for row in store.list_messages(game["id"])],
                ["игровое"],
            )
            self.assertEqual(
                [row["content"] for row in store.list_messages(normal["id"])],
                ["обычное"],
            )

    def test_game_mode_survives_store_reopen(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
            path = Path(temp_dir) / "state.db"
            store = ChatStore(path)
            game = store.create_session("GAME COACH")
            store.set_session_mode(game["id"], "GAME")
            store.add_message(chat_id=game["id"], role="user", content="совет")

            reopened = ChatStore(path)

            self.assertEqual(reopened.get_session_mode(game["id"]), "GAME")
            self.assertEqual(
                [row["content"] for row in reopened.list_messages(game["id"])],
                ["совет"],
            )


if __name__ == "__main__":
    unittest.main()
