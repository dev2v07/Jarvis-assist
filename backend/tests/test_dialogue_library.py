"""Voice 2.0 stage 5: scripted dialogue that asks, clarifies and follows up."""

import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from services.dialogue_library import DialogueLibrary, DialogueState


def write_pack(folder: Path, name: str, payload: dict) -> None:
    (folder / name).write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


class DialogueLibraryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        write_pack(root, "a.json", {"nodes": [
            {"id": "diag.cook.root", "group": "diag.cook.root", "kind": "clarify",
             "text": "Сколько у вас времени: быстро или можно долго?", "expects": "choice",
             "choices": {"fast": ["быстро", "15"], "long": ["долго", "час"]},
             "next": {"fast": "node:diag.cook.fast", "long": "node:diag.cook.long"},
             "query_patterns": ["что приготовить"], "lite": True},
            {"id": "diag.cook.fast", "kind": "answer", "text": "Омлет с сыром.", "lite": True},
            {"id": "diag.cook.long", "kind": "answer", "text": "Запеканка.", "lite": True},
            {"id": "card.details_offer.v1", "group": "card.details_offer", "kind": "followup",
             "text": "Хорошо. Хотите ещё что-нибудь?", "lite": True},
            {"id": "card.enc:0002.fu_answer", "kind": "followup", "text": "Потому что так устроен свет.", "lite": True},
            {"id": "card.enc:0001.more", "kind": "followup", "text": "Подробности про небо.", "lite": True},
        ]})
        write_pack(root, "b.json", {"nodes": [], "branches": [
            {"card_ref": "enc:0001", "follow_up": "Рассказать, почему так?", "expects": "yes_no",
             "next": {"yes": "card:enc:0002", "no": "group:card.details_offer"}},
            {"card_ref": "enc:0003", "follow_up": "Ещё?", "expects": "yes_no",
             "next": {"yes": "pending:B2:enc:0003", "no": "group:card.details_offer"}},
        ], "short_titles": {"enc:0001": "небо"}})
        self.library = DialogueLibrary(root, lite_only=False)

    def tearDown(self):
        self.tmp.cleanup()

    def test_entry_asks_a_clarifying_question_then_follows_the_choice(self):
        first = self.library.entry("Джарвис, что приготовить на ужин?")
        self.assertIn("быстро", first.text)
        self.assertEqual(first.state.expects, "choice")
        second = self.library.reply("давай что-нибудь быстро", first.state)
        self.assertEqual(second.text, "Омлет с сыром.")

    def test_card_follow_up_yes_no_and_more(self):
        offer = self.library.follow_up("enc:0001")
        self.assertEqual(offer.text, "Рассказать, почему так?")
        self.assertEqual(self.library.reply("да, конечно", offer.state).text, "Потому что так устроен свет.")
        self.assertIn("ещё что-нибудь", self.library.reply("нет, не надо", offer.state).text)
        self.assertEqual(self.library.reply("подробнее", offer.state).text, "Подробности про небо.")

    def test_b3_override_makes_follow_up_answer_ask_deeper(self):
        root = self.library.root
        write_pack(root, "c_b3.json", {"nodes": [
            {"id": "deep.enc:0002.l3", "kind": "followup", "text": "Глубже: про длины волн.", "lite": True},
        ], "fu_answer_overrides": [
            {"node": "card.enc:0002.fu_answer", "next": {"yes": "node:deep.enc:0002.l3", "no": "group:card.details_offer"}},
        ]})
        self.library._loaded_mtime = -1
        offer = self.library.follow_up("enc:0001")
        first = self.library.reply("да", offer.state)
        self.assertEqual(first.text, "Потому что так устроен свет.")
        self.assertEqual(first.state.expects, "yes_no")
        self.assertEqual(self.library.reply("давай", first.state).text, "Глубже: про длины волн.")

    def test_pending_branch_is_not_offered(self):
        self.assertIsNone(self.library.follow_up("enc:0003"))

    def test_unrelated_answer_is_not_captured(self):
        offer = self.library.follow_up("enc:0001")
        self.assertIsNone(self.library.reply("какая завтра погода", offer.state))

    def test_state_expires(self):
        state = DialogueState(expects="yes_no", next={"yes": "card:enc:0002"}, expires=time.monotonic() - 1)
        self.assertIsNone(self.library.reply("да", state))

    def test_card_text_falls_back_to_knowledge(self):
        self.library.knowledge = SimpleNamespace(get=lambda card: {"answer": "Текст карточки."} if card == "enc:0009" else None)
        self.assertEqual(self.library.resolve("card:enc:0009").text, "Текст карточки.")

    def test_real_packs_load(self):
        from services.dialogue_library import ROOT

        if not ROOT.is_dir():
            self.skipTest("no dialogue packs in this checkout")
        library = DialogueLibrary(ROOT, lite_only=False)
        library.ensure_loaded()
        self.assertGreater(len(library.nodes), 100)


class VoiceDialogueWiringTests(unittest.TestCase):
    def test_voice_runtime_speaks_dialogue_and_keeps_state(self):
        from unittest.mock import patch

        from services import dialogue_library
        from services.voice_runtime import VoiceRuntime

        runtime = VoiceRuntime.__new__(VoiceRuntime)
        runtime._enabled = False
        runtime._current_turn_id = ""
        spoken = []
        runtime._speak_feedback = spoken.append
        runtime._persist_voice_assistant = lambda *a: None
        runtime._remember_conversation_turn = lambda *a, **k: None
        runtime._voice_chat_id = lambda: "c"
        state = DialogueState(expects="yes_no", next={"yes": "node:x"}, expires=time.monotonic() + 60)
        reply = dialogue_library.DialogueReply(text="Вот ответ.", state=None)
        runtime._dialogue_state = state
        with patch.object(dialogue_library.DIALOGUE, "reply", return_value=reply):
            self.assertTrue(runtime._handle_dialogue("да"))
        self.assertEqual(spoken, ["Вот ответ."])
        self.assertIsNone(runtime._dialogue_state)
        with patch.object(dialogue_library.DIALOGUE, "entry", return_value=None):
            self.assertFalse(runtime._handle_dialogue("почему небо голубое"))


if __name__ == "__main__":
    unittest.main()
