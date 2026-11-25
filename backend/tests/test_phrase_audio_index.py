"""Pre-generated phrase audio: lookup by exact text, playback only for Fish Jarvis."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from services.phrase_audio_index import PhraseAudioIndex, phrase_key


class PhraseAudioIndexTest(unittest.TestCase):
    def test_lookup_by_normalized_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "a.wav"
            wav.write_bytes(b"RIFF")
            index = Path(tmp) / "index.json"
            index.write_text(json.dumps({"phrases": {phrase_key("Привет,  сэр."): str(wav)}}), encoding="utf-8")
            phrases = PhraseAudioIndex(index)
            self.assertEqual(phrases.lookup(" Привет, сэр. "), wav)
            self.assertIsNone(phrases.lookup("Другая фраза"))

    def test_dialogue_index_is_read_too(self):
        with tempfile.TemporaryDirectory() as tmp:
            main_wav, dialogue_wav = Path(tmp) / "a.wav", Path(tmp) / "b.wav"
            main_wav.write_bytes(b"RIFF")
            dialogue_wav.write_bytes(b"RIFF")
            index, dialogue = Path(tmp) / "index.json", Path(tmp) / "index_dialogue.json"
            index.write_text(json.dumps({"phrases": {phrase_key("Да, сэр."): str(main_wav)}}), encoding="utf-8")
            dialogue.write_text(json.dumps({"phrases": {
                phrase_key("На какое время, сэр?"): str(dialogue_wav),
                phrase_key("Да, сэр."): str(dialogue_wav),
            }}), encoding="utf-8")
            phrases = PhraseAudioIndex(index, extra_paths=(dialogue,))
            self.assertEqual(phrases.lookup("На какое время, сэр?"), dialogue_wav)
            self.assertEqual(phrases.lookup("Да, сэр."), main_wav)  # main index wins
            self.assertEqual(len(phrases), 2)

    def test_runtime_uses_wav_only_for_fish_jarvis(self):
        from services.voice_runtime import VoiceRuntime

        with mock.patch("voice_engine.tts._voice_models") as models, \
                mock.patch("services.phrase_audio_index.PHRASE_AUDIO") as phrases:
            phrases.lookup.return_value = Path("x.wav")
            models.selected_id = "fish_jarvis"
            self.assertEqual(VoiceRuntime._pregenerated_phrase("текст"), Path("x.wav"))
            models.selected_id = "silero"
            self.assertIsNone(VoiceRuntime._pregenerated_phrase("текст"))


if __name__ == "__main__":
    unittest.main()
