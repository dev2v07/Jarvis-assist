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
