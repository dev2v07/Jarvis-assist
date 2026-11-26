"""Voice 2.0 stage 5: offline games, crisis safety on every turn, psychologist sessions."""

import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services import safety_guard
from services.psy_sessions import FORGET, PsySessions, mood_value
from services.voice_games import Cities, GuessNumber, VoiceGames, last_letter


class GamesTests(unittest.TestCase):
    def test_guess_number_hints_and_win(self):
        game = GuessNumber(random.Random(1))
        game.start()
        target = game.target
        self.assertEqual(game.turn(str(target - 1) if target > 1 else "0"), "Больше, сэр.")
        self.assertIn("Угадали", game.turn(f"наверное {target}"))
        self.assertFalse(game.active)

    def test_guess_number_understands_words(self):
        game = GuessNumber(random.Random(2))
        game.start()
        game.target = 50
        self.assertEqual(game.turn("сорок"), "Больше, сэр.")
        self.assertIn("Угадали", game.turn("пятьдесят"))

    def test_cities_rules(self):
        game = Cities(random.Random(3))
        game.start()
        letter = game.need
        wrong = "ж" if letter != "ж" else "м"
        self.assertIn("на букву", game.turn(wrong + "уково"))
        reply = game.turn(letter + "ород")
        self.assertTrue(reply)
        self.assertIn(letter + "ород", game.used)

    def test_last_letter_skips_soft_sign(self):
        self.assertEqual(last_letter("Казань"), "н")
        self.assertEqual(last_letter("Грозный"), "н")

    def test_stop_ends_game(self):
        games = VoiceGames()
        games.start("game.guess_number")
        self.assertTrue(games.active)
        self.assertIn("заканчиваем", games.turn("хватит"))
        self.assertFalse(games.active)


class SafetyTests(unittest.TestCase):
    def test_direct_phrases(self):
        self.assertEqual(safety_guard.risk_level("иногда я просто не хочу жить"), "direct")
        self.assertEqual(safety_guard.risk_level("Думаю покончить с собой"), "direct")
        self.assertEqual(safety_guard.risk_level("как приготовить борщ"), "")

    def test_reply_falls_back_to_builtin_text_with_112(self):
        with patch("services.dialogue_library.DIALOGUE.resolve", return_value=None), \
                patch("services.user_location.get_home_address", return_value="Москва"), \
                patch.dict("services.dialogue_library.DIALOGUE.groups", {}, clear=True):
            reply = safety_guard.safety_reply("direct")
        self.assertIn("112", reply.text)

    def test_contacts_follow_the_home_address_country(self):
        with patch("services.user_location.get_home_address", return_value="Алматы, ул. Абая 10"):
            self.assertEqual(safety_guard.home_country(), "kz")
            self.assertIn("111", safety_guard.crisis_contacts())
            self.assertNotIn("8-800", safety_guard.crisis_contacts())
        with patch("services.user_location.get_home_address", return_value="Москва, Тверская 1"):
            self.assertIn("8-800-333-44-34", safety_guard.crisis_contacts())
        with patch("services.user_location.get_home_address", return_value=""):
            self.assertEqual(safety_guard.home_country(), "other")
            self.assertNotIn("051", safety_guard.crisis_contacts())

    def test_voice_never_asks_a_model_on_risk(self):
        from services.voice_runtime import VoiceRuntime

        runtime = VoiceRuntime.__new__(VoiceRuntime)
        runtime._enabled = False
        runtime._current_turn_id = ""
        spoken = []
        runtime._speak_feedback = spoken.append
        runtime._persist_voice_assistant = lambda *a: None
        runtime._remember_conversation_turn = lambda *a, **k: None
        runtime._voice_chat_id = lambda: "c"
        self.assertTrue(runtime._handle_safety("я не хочу больше жить"))
        self.assertTrue(spoken and spoken[0])
        self.assertFalse(runtime._handle_safety("какая погода"))


class PsySessionsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.sessions = PsySessions(Path(self.tmp.name) / "psy.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_save_templates_forget(self):
        self.sessions.save({"mood_before": "три", "mood_after": "6", "topic": "работа", "homework": "дневник"})
        values = self.sessions.template_values()
        self.assertEqual(values["last_topic"], "работа")
        self.assertEqual(values["last_mood_before"], 3)
        self.assertEqual(self.sessions.forget(), 1)
        self.assertEqual(self.sessions.template_values(), {})

    def test_referral_after_three_low_sessions(self):
        for _ in range(3):
            self.sessions.save({"mood_before": "2", "topic": "x"})
        self.assertTrue(self.sessions.needs_referral())

    def test_mood_and_forget_phrases(self):
        self.assertEqual(mood_value("где-то семь"), 7)
        self.assertIsNone(mood_value("плохо"))
        self.assertTrue(FORGET.search("джарвис забудь наши сессии"))


if __name__ == "__main__":
    unittest.main()
