"""Voice 2.0 stage 4: dispatcher order for voice commands (Phase D routing map)."""

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from services.voice_runtime import VoiceRuntime

ROOT = Path(__file__).resolve().parents[1]


class VoiceCommandRoutingTests(unittest.TestCase):
    def _route(self, text):
        import computer_control
        from services.app_control_service import APP_CONTROL
        from services.command_bridge import COMMANDS
        from services.sysadmin_service import SYSADMIN

        runtime = VoiceRuntime(ROOT, knowledge_search_service=SimpleNamespace(_local_responses=None))
        runtime._enabled = False
        runtime._extract_command = lambda value: value
        runtime._say_wav = lambda *a, **k: None
        runtime._speak_feedback = lambda *a, **k: None
        runtime._persist_voice_user = lambda *a, **k: True
        runtime._persist_voice_assistant = lambda *a, **k: None
        hits = []

        def record(name):
            return lambda *a, **k: (hits.append(name), SimpleNamespace(status="SUCCESS", message="ok", text="ok"))[1]

        def bridge(text, **kwargs):
            match = COMMANDS._match(text, "voice")
            if match is None:
                return None
            hits.append("service:" + match[1].id)
            return {"status": "done", "text": "ok"}

        with mock.patch.object(computer_control, "run_command",
                               side_effect=lambda c: (hits.append("legacy:" + str(computer_control.find_intent(c))), True)[1]), \
                mock.patch.object(computer_control, "has_pending_confirmation", return_value=False), \
                mock.patch.object(computer_control, "get_last_command_feedback", return_value=""), \
                mock.patch.object(computer_control, "close_application_from_command",
                                  side_effect=lambda c: (hits.append("close_app"), True)[1]), \
                mock.patch.object(APP_CONTROL, "open", side_effect=record("app_open")), \
                mock.patch.object(APP_CONTROL, "open_tool", side_effect=record("open_tool")), \
                mock.patch.object(COMMANDS, "handle", side_effect=bridge), \
                mock.patch("services.app_command_service.APP_COMMANDS.execute",
                           side_effect=lambda cmd: (hits.append("app:" + cmd.action), SimpleNamespace(
                               status="SUCCESS", message="ok"))[1]), \
                mock.patch.object(SYSADMIN, "execute",
                                  side_effect=lambda action, params=None, chat_id="default":
                                  (hits.append("sysadmin:" + action), SimpleNamespace(text="ok"))[1]), \
                mock.patch.object(runtime, "_respond_conversationally", side_effect=lambda *a, **k: None, create=True):
            try:
                runtime._handle_transcript(text)
            except Exception:  # noqa: BLE001 - conversation path needs a live model
                pass
        return hits[0] if hits else "conversation"

    def test_yaml_off_key_is_a_string(self):
        import computer_control

        self.assertIn("off", computer_control.COMMANDS)
        self.assertNotIn(False, computer_control.COMMANDS)

    def test_power_and_sound_phrases_reach_their_commands(self):
        self.assertEqual(self._route("выключи компьютер"), "legacy:shutdown")
        self.assertEqual(self._route("включи звук"), "legacy:sound_on")
        self.assertEqual(self._route("выключи музыку"), "legacy:music_off")
        # «Закрой (мой) компьютер» closes the Explorer window, never a shutdown.
        self.assertEqual(self._route("закрой мой компьютер"), "app:close")
        self.assertEqual(self._route("закрой компьютер"), "app:close")

    def test_game_mode_service_owns_game_mode_phrases(self):
        self.assertEqual(self._route("включи игровой режим"), "service:game_mode.on")

    def test_precise_newer_handlers_are_kept(self):
        self.assertEqual(self._route("открой диспетчер задач"), "open_tool")
        self.assertEqual(self._route("открой калькулятор"), "app_open")
        self.assertEqual(self._route("закрой калькулятор"), "close_app")

    def test_read_only_pc_questions_use_the_sysadmin_service(self):
        self.assertEqual(self._route("сколько занято оперативной памяти"), "sysadmin:memory")
        self.assertEqual(self._route("насколько загружен процессор"), "sysadmin:cpu")

    def test_conversation_is_not_turned_into_a_command(self):
        self.assertEqual(self._route("почему небо голубое"), "conversation")


if __name__ == "__main__":
    unittest.main()
