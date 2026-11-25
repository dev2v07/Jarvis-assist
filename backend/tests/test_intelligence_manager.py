"""Voice 2.0 stage 3: automatic provider choice, fallback, no lost context."""

import threading
import time
import unittest
from unittest.mock import patch

from services import intelligence_manager as im
from services.provider_adapters import ProviderRequestError, ProviderResponse


class FakeAdapter:
    behaviour: dict = {}
    seen: dict = {}

    def __init__(self, name):
        self.name = name
        self.model = f"{name}-model"

    def configuration_status(self):
        return {"configured": self.behaviour.get(self.name, {}).get("configured", True)}

    def stream_chat(self, messages, system_prompt=None):
        self.seen.setdefault(self.name, []).append(messages)
        spec = self.behaviour.get(self.name, {})
        if spec.get("delay"):
            time.sleep(spec["delay"])
        for piece in spec.get("pieces", ["ok"]):
            yield piece
        if spec.get("fail_after"):
            raise ProviderRequestError(self.name, "stream_error", spec.get("status"))
        if spec.get("fail"):
            raise ProviderRequestError(self.name, "down", spec.get("status"))

    def chat(self, messages, system_prompt=None):
        spec = self.behaviour.get(self.name, {})
        if spec.get("fail"):
            raise ProviderRequestError(self.name, "down", spec.get("status"))
        return ProviderResponse(provider=self.name, model=self.model, text="".join(spec.get("pieces", ["ok"])))


def env(values):
    return lambda key, default="": values.get(key, default)


class IntelligenceManagerTests(unittest.TestCase):
    def setUp(self):
        FakeAdapter.behaviour = {}
        FakeAdapter.seen = {}
        self.patch = patch.object(im, "build_provider_adapter", side_effect=lambda name, config=None: FakeAdapter(name))
        self.patch.start()
        self.allowed = patch.object(im.IntelligenceManager, "_allowed", staticmethod(lambda provider: True))
        self.allowed.start()
        self.manager = im.IntelligenceManager()
        self.env = env({"HEL_LLM_ENABLED_PROVIDERS": "ollama,freellmapi"})

    def tearDown(self):
        self.patch.stop()
        self.allowed.stop()

    def _run(self, text="Объясни подробно, как работает чёрная дыра", purpose="text", getenv=None):
        messages = [{"role": "user", "content": "Я разрабатываю Jarvis Browser"},
                    {"role": "assistant", "content": "Понял, сэр."},
                    {"role": "user", "content": text}]
        return "".join(self.manager.stream(messages, "sys", {}, getenv or self.env, purpose=purpose))

    def test_auto_prefers_free_cloud_then_local(self):
        order = self.manager.candidates(self.env, {}, purpose="text", text="Объясни теорию относительности")
        self.assertEqual(order, ["nvidia", "freellmapi", "ollama"])

    def test_short_voice_question_starts_locally(self):
        order = self.manager.candidates(self.env, {}, purpose="voice", text="Как дела?")
        self.assertEqual(order[0], "ollama")
        complex_order = self.manager.candidates(self.env, {}, purpose="voice", text="Почему небо голубое?")
        self.assertEqual(complex_order[0], "nvidia")

    def test_modes(self):
        self.assertEqual(self.manager.candidates(env({"HEL_INTELLIGENCE_MODE": "local"}), {}), ["ollama"])
        online = self.manager.candidates(env({"HEL_INTELLIGENCE_MODE": "online",
                                              "HEL_LLM_ENABLED_PROVIDERS": "freellmapi"}), {})
        self.assertNotIn("ollama", online)
        self.assertEqual(self.manager.candidates(env({"HEL_INTELLIGENCE_MODE": "nvidia"}), {}), ["nvidia", "ollama"])

    def test_cloud_down_switches_to_local_with_same_context(self):
        FakeAdapter.behaviour = {"nvidia": {"fail": True, "pieces": []}, "freellmapi": {"fail": True, "pieces": []},
                                 "ollama": {"pieces": ["Ускорить Jarvis Browser можно так."]}}
        reply = self._run("Как лучше ускорить его работу? Объясни.")
        self.assertIn("Jarvis Browser", reply)
        local_messages = FakeAdapter.seen["ollama"][0]
        self.assertEqual(local_messages[0]["content"], "Я разрабатываю Jarvis Browser")
        self.assertEqual(self.manager.last_provider, "ollama")

    def test_cut_reply_is_continued_without_repeating(self):
        FakeAdapter.behaviour = {"nvidia": {"pieces": ["Первая часть. "], "fail_after": True},
                                 "freellmapi": {"pieces": ["Вторая часть."]}}
        reply = self._run()
        self.assertEqual(reply, "Первая часть. Вторая часть.")
        continued = FakeAdapter.seen["freellmapi"][0]
        self.assertEqual(continued[-2], {"role": "assistant", "content": "Первая часть. "})
        self.assertIn("Не повторяй", continued[-1]["content"])

    def test_slow_cloud_voice_falls_back_within_budget(self):
        FakeAdapter.behaviour = {"nvidia": {"delay": 2.0}, "freellmapi": {"delay": 2.0},
                                 "ollama": {"pieces": ["локально"]}}
        began = time.monotonic()
        reply = self._run("Почему небо голубое?", purpose="voice",
                          getenv=env({"HEL_LLM_ENABLED_PROVIDERS": "freellmapi", "HEL_FIRST_TOKEN_BUDGET_MS": "200"}))
        self.assertEqual(reply, "локально")
        self.assertLess(time.monotonic() - began, 1.5)
        self.assertFalse(self.manager.health("nvidia").available(time.monotonic()))

    def test_region_block_and_auth_errors_pause_provider(self):
        FakeAdapter.behaviour = {"nvidia": {"fail": True, "status": 451, "pieces": []},
                                 "freellmapi": {"fail": True, "status": 401, "pieces": []}}
        self._run()
        self.assertTrue(self.manager.health("nvidia").region_blocked)
        order = self.manager.candidates(self.env, {}, purpose="text", text="Объясни")
        self.assertEqual(order, ["ollama"])

    def test_transient_errors_open_breaker_after_three(self):
        error = ProviderRequestError("nvidia", "down", 503)
        for _ in range(2):
            self.manager.record_failure("nvidia", error)
        self.assertTrue(self.manager.health("nvidia").available(time.monotonic()))
        self.manager.record_failure("nvidia", error)
        self.assertFalse(self.manager.health("nvidia").available(time.monotonic()))
        self.manager.record_success("nvidia", 1.0)
        self.assertTrue(self.manager.health("nvidia").available(time.monotonic()))

    def test_unconfigured_provider_is_skipped(self):
        FakeAdapter.behaviour = {"nvidia": {"configured": False}}
        order = self.manager.candidates(self.env, {}, purpose="text", text="Объясни")
        self.assertNotIn("nvidia", order)

    def test_chat_falls_back(self):
        FakeAdapter.behaviour = {"nvidia": {"fail": True}, "freellmapi": {"fail": True},
                                 "ollama": {"pieces": ["локальный ответ"]}}
        response = self.manager.chat([{"role": "user", "content": "Объясни"}], None, {}, self.env)
        self.assertEqual(response.text, "локальный ответ")

    def test_stop_ends_stream(self):
        stop = threading.Event()
        stop.set()
        self.assertEqual(list(self.manager.stream([{"role": "user", "content": "x"}], None, {}, self.env, stop=stop)), [])


class NvidiaAdapterTests(unittest.TestCase):
    def test_nvidia_preset_disables_thinking_and_needs_only_key(self):
        from services.provider_adapters import build_provider_adapter

        adapter = build_provider_adapter("nvidia", {"HEL_NVIDIA_API_KEY": "test-key"})
        self.assertTrue(adapter.configuration_status()["configured"])
        self.assertEqual(adapter.base_url, "https://integrate.api.nvidia.com/v1")
        self.assertEqual(adapter.model, "nvidia/nemotron-3.5-bolt-e4b")
        self.assertFalse(adapter._extra_body()["chat_template_kwargs"]["enable_thinking"])
        self.assertFalse(build_provider_adapter("nvidia", {}).configuration_status()["configured"])


if __name__ == "__main__":
    unittest.main()
