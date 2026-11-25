"""Behavioral checks for chat-turn reliability (A24-005, A24-006, provider errors).

These tests drive the real ``POST /chat`` handler, the real MessageBus and the
real MainAgent/ExecutorAgent/SocialAgent against a temporary ChatStore.  They
never touch the user's database or a real provider.
"""

from __future__ import annotations

import asyncio
import os
import tempfile
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException

from api.routers.chat import ChatRequest, create_chat_router
from agents.main_agent import MainAgent
from core.agent_base import Agent, ChatTurnFailed
from core.message_bus import MessageBus
from services.chat_store import ChatStore
from services.runtime_service import RuntimeRegistry


class _NoConfirmations:
    def pending_for(self, _chat_id):
        return None

    def consume_cancelled_confirmation(self, _chat_id, _message):
        return None


class _SelfLearningStub:
    mode = "self_learning"


class _ScriptedPlanner(Agent):
    """Stands in for the planner; ``behaviour`` decides how the turn ends."""

    def __init__(self, bus, behaviour):
        super().__init__("planner", bus)
        self.behaviour = behaviour

    async def handle_message(self, msg):
        payload = msg["payload"]
        if self.behaviour == "raise":
            raise RuntimeError("boom with secret-looking text sk-123")
        if self.behaviour == "silent":
            return
        if self.behaviour == "fail":
            await self.bus.send("main", {
                "type": "request_failed",
                "payload": {"original_msg_id": payload["id"], "error": "Провайдер недоступен"},
            })
            return
        await self.bus.send("main", {
            "type": "final_response",
            "payload": {"original_msg_id": payload["id"], "result": "готово"},
        })


class ChatTurnReliabilityTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.store = ChatStore(Path(self.tmp.name) / "state.sqlite3")
        self.registry = RuntimeRegistry()

    def tearDown(self):
        self.tmp.cleanup()

    def _run_turn(self, behaviour, *, timeout=None):
        async def scenario():
            bus = MessageBus()
            main = MainAgent(bus, app=None)
            planner = _ScriptedPlanner(bus, behaviour)
            main.start()
            planner.start()
            _router, chat = create_chat_router(
                chat_store=self.store,
                runtime_registry=self.registry,
                active_chat_tasks={},
                bus=bus,
                main_agent=main,
                self_learning_service=None,
                FILE_OPERATIONS=_NoConfirmations(),
                SYSADMIN=_NoConfirmations(),
                SelfLearningService=_SelfLearningStub,
            )
            turn_id = str(uuid.uuid4())
            env = {"JARVIS_CHAT_TURN_TIMEOUT": str(timeout)} if timeout else {}
            try:
                with patch.dict(os.environ, env):
                    # Outer guard: a regression must fail the test, not hang it.
                    result = await asyncio.wait_for(
                        chat(ChatRequest(message="привет", chat_id="t1", turn_id=turn_id)),
                        timeout=20,
                    )
                return result, None, turn_id, main
            except HTTPException as error:
                return None, error, turn_id, main
            finally:
                await planner.stop()
                await main.stop()

        return asyncio.run(scenario())

    def _roles(self):
        return [m["role"] for m in self.store.list_messages("t1", limit=50)]

    def _turn_events(self, turn_id):
        return [e["event_type"] for e in self.registry.list_events(turn_id=turn_id, limit=256)]

    def test_successful_turn_persists_answer(self):
        result, error, turn_id, _ = self._run_turn("answer")
        self.assertIsNone(error)
        self.assertEqual(result["response"], "готово")
        self.assertEqual(self._roles(), ["user", "assistant"])
        self.assertIn("turn.completed", self._turn_events(turn_id))

    def test_agent_exception_ends_turn_instead_of_hanging(self):
        result, error, turn_id, main = self._run_turn("raise")
        self.assertIsNone(result)
        self.assertEqual(error.status_code, 502)
        self.assertIn("planner", error.detail)
        self.assertNotIn("sk-123", error.detail)
        self.assertEqual(main.pending, {})
        self.assertEqual(self._roles(), ["user"])
        self.assertIn("turn.failed", self._turn_events(turn_id))
        self.assertNotIn("turn.completed", self._turn_events(turn_id))

    def test_request_failed_is_an_error_not_a_stored_answer(self):
        _result, error, turn_id, _ = self._run_turn("fail")
        self.assertEqual(error.status_code, 502)
        self.assertEqual(error.detail, "Провайдер недоступен")
        self.assertEqual(self._roles(), ["user"])
        self.assertIn("turn.failed", self._turn_events(turn_id))

    def test_turn_has_server_side_timeout(self):
        _result, error, turn_id, main = self._run_turn("silent", timeout=5)
        self.assertEqual(error.status_code, 504)
        self.assertEqual(main.pending, {})
        self.assertEqual(self._roles(), ["user"])
        self.assertIn("turn.failed", self._turn_events(turn_id))


class SocialAgentFailureTest(unittest.TestCase):

    def _run(self, stream):
        from agents.social_agent import SocialAgent
        from agents.executor_agent import ExecutorAgent

        async def scenario():
            bus = MessageBus()
            bus.register_agent("main")
            social = SocialAgent(bus)
            executor = ExecutorAgent(bus)
            executor.sessions["r1"] = {"steps": [{"title": "x"}], "index": 0, "results": []}
            fake = SimpleNamespace(chat_stream=stream)
            with patch("agents.social_agent.llm_service", fake):
                await social.handle_message({
                    "type": "tool_request",
                    "payload": {"original_msg_id": "r1", "step": "привет"},
                })
            to_executor = await bus.receive("executor")
            await executor.handle_message(to_executor)
            to_main = await bus.receive("main")
            return to_executor, to_main, executor

        return asyncio.run(scenario())

    def test_provider_exception_becomes_turn_failure(self):
        async def failing(*_a, **_k):
            raise RuntimeError("connection refused")
            yield ""  # pragma: no cover

        to_executor, to_main, executor = self._run(failing)
        self.assertEqual(to_executor["type"], "tool_failed")
        self.assertEqual(to_main["type"], "request_failed")
        self.assertIn("connection refused", to_main["payload"]["error"])
        self.assertNotIn("r1", executor.sessions)

    def test_empty_stream_is_not_a_successful_answer(self):
        async def empty(*_a, **_k):
            if False:  # pragma: no cover
                yield ""

        to_executor, to_main, _ = self._run(empty)
        self.assertEqual(to_executor["type"], "tool_failed")
        self.assertEqual(to_main["type"], "request_failed")
        self.assertIn("пустой", to_main["payload"]["error"])


class LLMServiceErrorCachingTest(unittest.TestCase):

    def setUp(self):
        from services import llm_service as module
        module._cache.clear()
        self.module = module

    def tearDown(self):
        self.module._cache.clear()

    def test_provider_failure_raises_and_is_not_cached(self):
        service = self.module.LocalLLMService(overrides={
            "HEL_LLM_PROVIDER": "ollama", "HEL_LLM_MAX_RETRIES": "0",
        })
        messages = [{"role": "user", "content": "кэш?"}]
        with patch("services.llm_service.build_provider_adapter") as build:
            build.return_value.chat.side_effect = TimeoutError("read timed out")
            with self.assertRaises(self.module.LLMProviderUnavailable) as ctx:
                asyncio.run(service.chat(messages))
            self.assertNotIn("stub", str(ctx.exception))
            # Provider recovered: the next identical request must reach it.
            build.return_value.chat.side_effect = None
            build.return_value.chat.return_value = SimpleNamespace(model="m", text="настоящий ответ")
            self.assertEqual(asyncio.run(service.chat(messages)), "настоящий ответ")

    def test_empty_completion_is_a_failure(self):
        service = self.module.LocalLLMService(overrides={"HEL_LLM_PROVIDER": "ollama"})
        with patch("services.llm_service.build_provider_adapter") as build:
            build.return_value.chat.return_value = SimpleNamespace(model="m", text="   ")
            with self.assertRaises(self.module.LLMProviderUnavailable):
                asyncio.run(service.chat([{"role": "user", "content": "пусто"}]))
        self.assertEqual(len(self.module._cache), 0)

    def test_configuration_error_is_not_cached(self):
        service = self.module.LocalLLMService(overrides={"HEL_LLM_PROVIDER": "claude"})
        result = asyncio.run(service.chat([{"role": "user", "content": "cfg"}]))
        self.assertIn("не настроен", result)
        self.assertEqual(len(self.module._cache), 0)


class UserCancelTest(unittest.TestCase):
    """«Стоп» ends the HTTP turn cleanly and stops the provider stream."""

    def test_user_cancel_returns_clean_409_and_marks_request(self):
        from api.routers.runtime import create_runtime_router

        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        store = ChatStore(Path(tmp.name) / "state.sqlite3")
        registry = RuntimeRegistry()
        tasks = {}

        async def scenario():
            bus = MessageBus()
            main = MainAgent(bus, app=None)
            planner = _ScriptedPlanner(bus, "silent")
            main.start()
            planner.start()
            _r, chat = create_chat_router(
                chat_store=store, runtime_registry=registry, active_chat_tasks=tasks,
                bus=bus, main_agent=main, self_learning_service=None,
                FILE_OPERATIONS=_NoConfirmations(), SYSADMIN=_NoConfirmations(),
                SelfLearningService=_SelfLearningStub,
            )
            runtime_router = create_runtime_router(
                runtime_registry=registry, active_chat_tasks=tasks,
                **{name: None for name in _runtime_router_extra_args()},
            )
            cancel = next(r.endpoint for r in runtime_router.routes if r.path == "/chat/cancel/{turn_id}")
            turn = asyncio.create_task(chat(ChatRequest(message="долго", chat_id="t1", turn_id="turn-x")))
            await asyncio.sleep(0.2)
            cancelled = await cancel("turn-x")
            response = await asyncio.wait_for(turn, 10)
            await planner.stop()
            await main.stop()
            return cancelled, response, main

        try:
            cancelled, response, main = asyncio.run(scenario())
        finally:
            tmp.cleanup()
        self.assertTrue(cancelled["cancelled"])
        self.assertEqual(response.status_code, 409)
        self.assertEqual(main.pending, {})
        events = [e["event_type"] for e in registry.list_events(turn_id="turn-x")]
        self.assertIn("turn.aborted", events)

    def test_cancelled_request_stops_social_stream(self):
        from agents.social_agent import SocialAgent
        from services.runtime_service import runtime_registry

        pulled = []
        closed = []

        async def stream(*_a, **_k):
            try:
                for index in range(1000):
                    pulled.append(index)
                    if index == 3:
                        runtime_registry.mark_request_cancelled("r-cancel")
                    yield f"t{index} "
                    await asyncio.sleep(0)
            finally:
                closed.append(True)

        async def scenario():
            bus = MessageBus()
            bus.register_agent("executor")
            social = SocialAgent(bus)
            with patch("agents.social_agent.llm_service", SimpleNamespace(chat_stream=stream)):
                await social.handle_message({
                    "type": "tool_request",
                    "payload": {"original_msg_id": "r-cancel", "step": "рассказ"},
                })
            return await bus.receive("executor")

        message = asyncio.run(scenario())
        self.assertLess(len(pulled), 10, "stream kept running after cancel")
        self.assertEqual(closed, [True], "provider stream not closed")
        self.assertEqual(message["type"], "tool_failed")

    def test_chat_stream_stops_pulling_after_consumer_leaves(self):
        from contextlib import aclosing
        from services import llm_service as module

        produced = []
        gate = __import__("threading").Event()

        class _Adapter:
            def stream_chat(self, _messages, _prompt):
                for index in range(10_000):
                    produced.append(index)
                    if index == 2:
                        gate.set()
                    yield "x"
                    __import__("time").sleep(0.001)

        service = module.LocalLLMService(overrides={"HEL_LLM_PROVIDER": "ollama"})

        async def scenario():
            with patch("services.llm_service.build_provider_adapter", return_value=_Adapter()):
                async with aclosing(service.chat_stream([{"role": "user", "content": "x"}])) as stream:
                    async for _delta in stream:
                        break
            await asyncio.sleep(0.3)

        asyncio.run(scenario())
        count = len(produced)
        __import__("time").sleep(0.2)
        self.assertEqual(len(produced), count, "producer thread still generating")
        self.assertLess(count, 1000)


def _runtime_router_extra_args():
    import inspect
    from api.routers.runtime import create_runtime_router

    params = inspect.signature(create_runtime_router).parameters
    return [name for name in params if name not in {"runtime_registry", "active_chat_tasks"}]


class StreamCompletenessTest(unittest.TestCase):
    """A stream that ends without its terminator is not a complete answer."""

    def _response(self, lines):
        return SimpleNamespace(
            status_code=200,
            iter_lines=lambda decode_unicode=True: iter(lines),
            close=lambda: None,
        )

    def test_ollama_stream_without_done_raises(self):
        from services.provider_adapters import ProviderRequestError, build_provider_adapter

        adapter = build_provider_adapter("ollama", {
            "HEL_OLLAMA_BASE_URL": "http://ollama.test", "HEL_OLLAMA_MODEL": "m",
        })
        with patch("services.provider_adapters.requests.post",
                   return_value=self._response(['{"message":{"content":"обор"},"done":false}'])):
            with self.assertRaises(ProviderRequestError) as ctx:
                list(adapter.stream_chat([{"role": "user", "content": "x"}]))
        self.assertIn("incomplete_stream", str(ctx.exception))

    def test_openai_stream_without_done_raises_and_with_done_passes(self):
        from services.provider_adapters import ProviderRequestError, build_provider_adapter

        adapter = build_provider_adapter("deepseek", {
            "HEL_DEEPSEEK_API_KEY": "test-key", "HEL_DEEPSEEK_MODEL": "m",
            "HEL_DEEPSEEK_BASE_URL": "http://deepseek.test",
        })
        chunk = 'data: {"choices":[{"delta":{"content":"при"}}]}'
        with patch("services.provider_adapters.requests.post", return_value=self._response([chunk])):
            with self.assertRaises(ProviderRequestError):
                list(adapter.stream_chat([{"role": "user", "content": "x"}]))
        with patch("services.provider_adapters.requests.post",
                   return_value=self._response([chunk, "data: [DONE]"])):
            self.assertEqual(list(adapter.stream_chat([{"role": "user", "content": "x"}])), ["при"])


if __name__ == "__main__":
    unittest.main()
