"""Personal library reader: reference parsing and verse clips (skips if the personal texts are absent).

unittest only (no pytest in jarvis_env), imported the same way as the other backend tests:
    $env:PYTHONPATH = "backend"; python -m unittest discover -s backend/tests -p "test_*.py"
"""

import json
import tempfile
import unittest
from pathlib import Path

from services.scripture_service import BOOKS_PATH, SCRIPTURE_PATH, ScriptureLibrary

CASES = {
    "прочти Исход 15:3": ("exo", 15, 3, 0),
    "прочти исход 15:3-6": ("exo", 15, 3, 6),
    "прочти третий стих пятнадцатой главы исхода": ("exo", 15, 3, 0),
    "почитай двадцать второй псалом": ("psa", 22, 0, 0),
    "прочитай евангелие от матфея глава пять стихи с третьего по двенадцатый": ("mat", 5, 3, 12),
    "прочитай первую главу бытия": ("gen", 1, 0, 0),
    "прочитай первое послание к коринфянам глава тринадцать": ("1co", 13, 0, 0),
    "прочитай третью книгу царств глава восемнадцать": ("1ki", 18, 0, 0),
    "прочитай послание иуды стих три": ("jud", 1, 3, 0),
    "прочти сто восемнадцатый псалом": ("psa", 118, 0, 0),
    "прочти луки 15 11-32": ("luk", 15, 11, 32),
}

BOOK_CASES = {
    "прочитай таинственный остров часть вторая глава третья": ("isl", 25),
    "прочитай таинственный остров глава пятая": ("isl", 5),
    "прочитай таинственный остров часть третья": ("isl", 43),
    "почитай робинзона часть третья": ("rob", 3),
}


@unittest.skipUnless(SCRIPTURE_PATH.is_file(), "personal Synodal text not installed")
class ScriptureParseTests(unittest.TestCase):
    def test_parse_reference(self):
        lib = ScriptureLibrary(audio_dir=SCRIPTURE_PATH.parent / "_none")
        for query, expected in CASES.items():
            with self.subTest(query=query):
                ref = lib.parse(query)
                self.assertTrue(ref is not None and not ref.error, ref)
                self.assertEqual((ref.book, ref.chapter, ref.verse_from, ref.verse_to), expected)

    def test_not_scripture(self):
        lib = ScriptureLibrary()
        for query in ["открой калькулятор", "прочитай новости", "какая погода в исходе дня", "включи музыку",
                      "почитай робинзона часть третья"]:
            with self.subTest(query=query):
                self.assertIsNone(lib.parse(query))

    def test_out_of_range_is_explained(self):
        ref = ScriptureLibrary().parse("прочитай исход глава 50")
        self.assertIsNotNone(ref)
        self.assertIn("40 глав", ref.error)

    def test_verse_clip_snaps_to_pause(self):
        try:
            import numpy as np
            import soundfile as sf
        except ImportError:
            self.skipTest("numpy/soundfile not installed")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            folder = tmp_path / "02_exo"
            folder.mkdir()
            rate, parts, timings, t = 16000, [], [], 0.0
            for verse in range(1, 6):
                parts += [0.3 * np.sin(np.arange(rate) * 2 * np.pi * 220 / rate).astype("float32"),
                          np.zeros(int(rate * 0.3), "float32")]
                timings.append({"v": verse, "start": round(t + 0.15, 2), "end": round(t + 0.8, 2)})  # estimates are off on purpose
                t += 1.3
            audio = np.concatenate(parts)
            with sf.SoundFile(str(folder / "exo_015.ogg"), "w", samplerate=rate, channels=1, format="OGG", subtype="VORBIS") as out:
                for i in range(0, len(audio), rate):
                    out.write(audio[i:i + rate])
            (folder / "exo_015.json").write_text(json.dumps({"verses": timings}), encoding="utf-8")
            lib = ScriptureLibrary(audio_dir=tmp_path)
            clip, _ = sf.read(str(lib.audio_clip(lib.parse("прочти исход 15:3"))))
            self.assertTrue(0.95 <= len(clip) / rate <= 1.4)  # one whole verse, not a fragment
            self.assertTrue(abs(clip[:50]).max() < 0.05 and abs(clip[-50:]).max() < 0.05)  # cut in silence


@unittest.skipUnless(BOOKS_PATH.is_file(), "personal books not built")
class PersonalBooksTests(unittest.TestCase):
    def test_book_references(self):
        lib = ScriptureLibrary(BOOKS_PATH, BOOKS_PATH.parent / "_none")
        for query, expected in BOOK_CASES.items():
            with self.subTest(query=query):
                ref = lib.parse(query)
                self.assertTrue(ref is not None and not ref.error, ref)
                self.assertEqual((ref.book, ref.chapter), expected)

    def test_book_library_ignores_bible(self):
        self.assertIsNone(ScriptureLibrary(BOOKS_PATH).parse("прочти исход 15:3"))

    def test_part_count_error(self):
        ref = ScriptureLibrary(BOOKS_PATH).parse("почитай робинзона часть сотая")
        self.assertIn("50 частей", ref.error)


if __name__ == "__main__":
    unittest.main()
