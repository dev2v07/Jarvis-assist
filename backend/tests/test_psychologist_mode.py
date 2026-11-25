from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agents.planner_agent import Planner
from agents.psychologist_agent import PsychologistAgent
from services.chat_store import ChatStore
from services.psychologist_mode import CRISIS_FOOTER, is_crisis, parse_switch


class _Bus:
    def __init__(self):
        self.sent = []

    def register_agent(self, name):
        pass

    async def send(self, target, message):
        self.sent.append((target, message))


def _fake_stream(reply: str, seen: dict):
    def factory(messages, system_prompt=None):
        seen["messages"] = messages
        seen["system_prompt"] = system_prompt

        async def gen():
            for part in reply.split(" "):
                yield part + " "

        return gen()

    return factory


class SwitchPhraseTests(unittest.TestCase):
    def test_on_phrases(self):
        for text in (
            "Джарвис, включи режим психолога",
            "режим психолога",
            "давай проведём сессию",
            "Давай проведем психологическую сессию!",
            "будь моим психологом",
            "мне нужен психолог",
        ):
            self.assertEqual(parse_switch(text), "on", text)

    def test_off_phrases(self):
        for text in ("закончим сессию", "Выключи режим психолога.", "давай завершим нашу сессию"):
            self.assertEqual(parse_switch(text), "off", text)

    def test_ordinary_text_is_not_a_switch(self):
        for text in (
            "я ходил к психологу вчера и мне не понравилось",
            "как проходит сессия у студентов",
            "привет",
        ):
            self.assertIsNone(parse_switch(text), text)

    def test_crisis_detection(self):
        for text in ("я больше не хочу жить", "Думаю о суициде", "хочется умереть", "иногда режу себя"):
            self.assertTrue(is_crisis(text), text)
        for text in ("я устал на работе", "умер мой кот, мне грустно"):
            self.assertFalse(is_crisis(text), text)


class PlannerRoutingTests(unittest.TestCase):
    def setUp(self):
        self.planner = Planner(_Bus())

    def test_on_switch_routes_to_psychologist(self):
        steps = self.planner.create_plan("включи режим психолога", "")
        self.assertEqual(steps[0]["route"], "psychologist")
        self.assertEqual(steps[0]["action"], "psych_on")

    def test_mode_routes_every_turn_even_command_like_text(self):
        steps = self.planner.create_plan("открой блокнот, мне тревожно", "psychologist")
        self.assertEqual(steps[0]["route"], "psychologist")
        self.assertEqual(steps[0]["action"], "session")

    def test_off_only_inside_the_mode(self):
        self.assertEqual(self.planner.create_plan("закончим сессию", "psychologist")[0]["action"], "psych_off")
        self.assertNotEqual(self.planner.create_plan("закончим сессию", "")[0].get("route"), "psychologist")

    def test_game_chat_is_not_switched(self):
        self.assertEqual(self.planner.create_plan("режим психолога", "game")[0]["route"], "game")


class PsychologistAgentTests(unittest.TestCase):
    def _run(self, payload, reply="Я вас слышу. Что сейчас сильнее всего беспокоит?", store=None):
        bus = _Bus()
        agent = PsychologistAgent(bus, chat_store=store)
        agent.publish_runtime_event = lambda *a, **k: None
        seen: dict = {}
        with patch("agents.psychologist_agent.llm_service.chat_stream", new=_fake_stream(reply, seen)):
            asyncio.run(agent.handle_message({"type": "tool_request", "payload": payload}))
        return bus, seen

    def test_session_turn_uses_history_and_therapy_prompt(self):
        bus, seen = self._run({
            "original_msg_id": "m1",
            "step": "Мне тревожно перед экзаменом",
            "step_meta": {"action": "session"},
            "history": [{"role": "user", "content": "Привет"}, {"role": "assistant", "content": "Здравствуйте"}],
        })
        self.assertIn("КПТ", seen["system_prompt"])
        self.assertNotIn("ВНИМАНИЕ", seen["system_prompt"])
        self.assertEqual(seen["messages"][0]["content"], "Привет")
        self.assertEqual(seen["messages"][-1]["content"], "Мне тревожно перед экзаменом")
        result = bus.sent[0][1]["payload"]["result"]
        self.assertTrue(result.startswith("Я вас слышу"))
        self.assertNotIn("112", result)

    def test_crisis_turn_gets_safety_answer_without_the_model(self):
        # Shared safety contract (safety_guard): no model writes a crisis reply.
        with patch("services.user_location.get_home_address", return_value="Алматы"):
            bus, seen = self._run({
                "original_msg_id": "m2",
                "step": "я не хочу больше жить",
                "step_meta": {"action": "session"},
            }, reply="Мне очень жаль, что вам так тяжело.")
        self.assertNotIn("system_prompt", seen)
        result = bus.sent[0][1]["payload"]["result"]
        self.assertIn("112", result)
        self.assertIn("111", result)
        self.assertNotIn("051", result)

    def test_crisis_contacts_survive_model_failure(self):
        bus = _Bus()
        agent = PsychologistAgent(bus)
        agent.publish_runtime_event = lambda *a, **k: None

        def broken(messages, system_prompt=None):
            raise RuntimeError("provider down")

        with patch("agents.psychologist_agent.llm_service.chat_stream", new=broken), \
                patch("services.user_location.get_home_address", return_value="Москва"):
            asyncio.run(agent.handle_message({"type": "tool_request", "payload": {
                "original_msg_id": "m3", "step": "хочу покончить с собой", "step_meta": {"action": "session"},
            }}))
        target, message = bus.sent[0]
        self.assertEqual(message["type"], "tool_result")
        self.assertIn("8-800-333-44-34", message["payload"]["result"])

    def test_on_and_off_switch_the_stored_mode(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
            store = ChatStore(Path(temp_dir) / "state.db")
            chat = store.create_session("Разговор")
            bus, _ = self._run(
                {"original_msg_id": "a", "chat_id": chat["id"], "step_meta": {"action": "psych_on"}}, store=store
            )
            self.assertEqual(store.get_session_mode(chat["id"]), "PSYCHOLOGIST")
            self.assertIn("Режим психолога включён", bus.sent[0][1]["payload"]["result"])

            bus, seen = self._run({
                "original_msg_id": "b", "chat_id": chat["id"], "step_meta": {"action": "psych_off"},
                "history": [{"role": "user", "content": "мне тревожно"}],
            }, reply="Сегодня мы разобрали тревогу.", store=store)
            self.assertIsNone(store.get_session_mode(chat["id"]))
            result = bus.sent[0][1]["payload"]["result"]
            self.assertIn("Сегодня мы разобрали тревогу", result)
            self.assertIn("режим психолога выключен", result)


if __name__ == "__main__":
    unittest.main()
