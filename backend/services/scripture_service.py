"""Personal library: read the Synodal Bible by reference («прочти Исход 15:3»).

Text : data/Bible/.internal/sources/personal/scripture/synodal.json  (jarvis.scripture/1)
Audio: data/Bible/.internal/audio/personal/bible/<NN_code>/<code>_<CCC>.ogg + .json verse timings
       (generate_bible_audio.py).  A verse or range is cut out of the chapter OGG;
       each cut point is moved to the quietest moment near the estimated boundary,
       so a verse never starts or ends mid-word.

Understands «Исход 15:3», «Исх 15:3-6», «прочти третий стих пятнадцатой главы Исхода»,
«почитай двадцать второй псалом», «Евангелие от Матфея глава пять стихи с третьего по
двенадцатый», «прочитай первую главу Бытия».  Personal content: absent files → no match.
"""

from __future__ import annotations

import hashlib
import json
import re
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTURE_PATH = ROOT / "data/Bible/.internal/sources/personal/scripture/synodal.json"
AUDIO_DIR = ROOT / "data/Bible/.internal/audio/personal/bible"
BOOKS_PATH = ROOT / "data/Bible/.internal/sources/personal/books/books.json"
BOOKS_AUDIO_DIR = ROOT / "data/Bible/.internal/audio/personal/books"
CLIP_DIR = Path(tempfile.gettempdir()) / "jarvis_scripture"

# ---------------------------------------------------------------- numbers
_UNITS = [("перв", 1), ("одн", 1), ("один", 1), ("втор", 2), ("два", 2), ("две", 2), ("трет", 3), ("три", 3),
          ("четверт", 4), ("четыр", 4), ("пят", 5), ("шест", 6), ("седьм", 7), ("сем", 7),
          ("восьм", 8), ("восем", 8), ("девят", 9)]
_TEENS = [("десят", 10), ("одиннадцат", 11), ("двенадцат", 12), ("тринадцат", 13), ("четырнадцат", 14),
          ("пятнадцат", 15), ("шестнадцат", 16), ("семнадцат", 17), ("восемнадцат", 18), ("девятнадцат", 19)]
_TENS = [("двадцат", 20), ("тридцат", 30), ("сорок", 40), ("пятьдесят", 50), ("пятидесят", 50),
         ("шестьдесят", 60), ("шестидесят", 60), ("семьдесят", 70), ("семидесят", 70),
         ("восемьдесят", 80), ("восьмидесят", 80), ("девяност", 90)]
_HUNDREDS = [("сто", 100), ("ста", 100), ("сот", 100)]
_ORDINAL_END = ("ый", "ий", "ой", "ая", "ое", "ого", "ому", "ом", "ую", "ью", "ей", "ые", "ых")


def _word_number(word: str) -> tuple[int, int] | None:
    """(value, rank) for a Russian number word; rank 3=hundreds, 2=tens/teens, 1=units."""
    if word in {"сто", "ста", "сотый", "сотого", "сотой", "сотом", "сотая"}:
        return 100, 3
    for table, rank in ((_TEENS, 2), (_TENS, 2)):
        for stem, value in sorted(table, key=lambda x: -len(x[0])):
            if word.startswith(stem):
                if stem == "десят" and not re.fullmatch(r"десят(ь|ый|ого|ой|ом|ая|ую|ому|ые|ых|и)?", word):
                    continue
                if stem == "сорок" and word not in {"сорок", "сорока", "сороковой", "сорокового", "сороковой", "сороковом", "сороковая", "сороковую"}:
                    continue
                return value, rank
    for stem, value in sorted(_UNITS, key=lambda x: -len(x[0])):
        if word.startswith(stem):
            rest = word[len(stem):]
            if len(rest) > 4:
                return None
            if stem == "сем" and rest not in {"ь", "и", "ью"}:
                continue
            if stem == "три" and rest not in {"", "х", "м", "ми"}:
                continue
            if stem in {"два", "две"} and rest not in {"", "х", "м", "ми", "ух", "ум"}:
                continue
            if stem == "одн" and rest not in {"а", "о", "у", "ой", "ого", "ом"}:
                continue
            return value, 1
    return None


def _is_ordinal(word: str) -> bool:
    return not word.isdigit() and word.endswith(_ORDINAL_END) and word not in {"три", "сто"}


# ---------------------------------------------------------------- books
# code: (full-word stems matched anywhere, abbreviations accepted only right before a number, ordinal of the book)
_BOOKS: dict[str, tuple[tuple[str, ...], tuple[str, ...], int]] = {
    "gen": (("бытие", "бытия", "бытии"), ("быт",), 0), "exo": (("исход",), ("исх",), 0),
    "lev": (("левит",), ("лев",), 0), "num": (("числа", "чисел"), ("чис",), 0),
    "deu": (("второзакон",), ("втор",), 0), "jos": (("навин",), ("нав",), 0),
    "jdg": (("судей", "суде"), ("суд",), 0), "rut": (("руфь", "руфи"), ("руф",), 0),
    "1sa": (("царств",), ("цар",), 1), "2sa": (("царств",), ("цар",), 2),
    "1ki": (("царств",), ("цар",), 3), "2ki": (("царств",), ("цар",), 4),
    "1ch": (("паралипоменон",), ("пар",), 1), "2ch": (("паралипоменон",), ("пар",), 2),
    "man": (("манасси",), (), 0), "ezr": (("ездр",), ("езд",), 1),
    "neh": (("неемии", "неемия"), ("неем",), 0), "2es": (("ездр",), ("езд",), 2),
    "tob": (("товит",), ("тов",), 0), "jdt": (("иудиф",), ("иудф",), 0),
    "est": (("есфир",), ("есф",), 0), "job": (("иова", "иов", "иове"), (), 0),
    "psa": (("псалом", "псалма", "псалме", "псалтир", "псалмы", "псалмов"), ("пс",), 0),
    "pro": (("притчи", "притч"), ("прит",), 0), "ecc": (("екклесиаст", "экклезиаст", "екклезиаст", "экклесиаст"), ("еккл",), 0),
    "sng": (("песнь песней", "песни песней", "песне песней"), ("песн",), 0),
    "wis": (("премудрост соломон", "премудрости соломона"), ("прем",), 0),
    "sir": (("сирах",), ("сир",), 0), "isa": (("исаи", "исайи"), ("ис",), 0),
    "jer": (("иереми",), ("иер",), 0), "lam": (("плач",), (), 0),
    "lje": (("послание иеремии",), (), 0), "bar": (("варух",), ("вар",), 0),
    "ezk": (("иезекиил",), ("иез",), 0), "dan": (("даниил",), ("дан",), 0),
    "hos": (("осии", "осия"), ("ос",), 0), "jol": (("иоил",), (), 0), "amo": (("амос",), ("ам",), 0),
    "oba": (("авди",), ("авд",), 0), "jon": (("ионы", "иона", "ионе"), ("ион",), 0),
    "mic": (("михе",), ("мих",), 0), "nam": (("наум",), (), 0), "hab": (("аввакум",), ("авв",), 0),
    "zep": (("софони",), ("соф",), 0), "hag": (("агге",), ("агг",), 0),
    "zec": (("захари",), ("зах",), 0), "mal": (("малахи",), ("мал",), 0),
    "1ma": (("маккав",), ("мак",), 1), "2ma": (("маккав",), ("мак",), 2), "3ma": (("маккав",), ("мак",), 3),
    "3es": (("ездр",), ("езд",), 3),
    "mat": (("матфе",), ("мф",), 0), "mrk": (("марка", "марку", "марк"), ("мк",), 0),
    "luk": (("луки", "лука", "луке"), ("лк",), 0), "jhn": (("иоанн",), ("ин",), 0),
    "act": (("деяни",), ("деян",), 0), "jas": (("иаков",), ("иак",), 0),
    "1pe": (("петр",), ("пет",), 1), "2pe": (("петр",), ("пет",), 2),
    "1jn": (("послание иоанна", "послании иоанна"), ("ин",), 1), "2jn": (("послание иоанна",), ("ин",), 2),
    "3jn": (("послание иоанна",), ("ин",), 3), "jud": (("иуды",), ("иуд",), 0),
    "rom": (("римлян",), ("рим",), 0), "1co": (("коринфян",), ("кор",), 1), "2co": (("коринфян",), ("кор",), 2),
    "gal": (("галат",), ("гал",), 0), "eph": (("ефесян", "эфесян"), ("еф",), 0),
    "php": (("филиппийц",), ("флп",), 0), "col": (("колоссян",), ("кол",), 0),
    "1th": (("фессалоникийц",), ("фес",), 1), "2th": (("фессалоникийц",), ("фес",), 2),
    "1ti": (("тимофе",), ("тим",), 1), "2ti": (("тимофе",), ("тим",), 2),
    "tit": (("титу", "тита"), ("тит",), 0), "phm": (("филимон",), ("флм",), 0),
    "heb": (("евреям", "евреев"), ("евр",), 0), "rev": (("откровени", "апокалипсис"), ("откр",), 0),
    # personal books (books.json, same schema; «главы» of Robinson are reading parts)
    "rob": (("робинзон",), (), 0), "isl": (("таинственный остров", "таинственного острова", "таинственном острове"), (), 0),
}
# «послание Иоанна» without an ordinal is 1 John; «Ездры» alone is Ezra (1 Ездры).
_READ_VERBS = re.compile(r"\b(прочт|прочит|почит|зачит|читай|процитир|процитуй|найди|открой|что сказано|что написано|включи)")
_MARK_CH = re.compile(r"^(глав|гл$|част)")
_MARK_VS = re.compile(r"^(стих|ст)$|^стих")
_BOOK_FILLER = {"книга", "книги", "книгу", "книге", "послание", "послания", "послании", "евангелие", "евангелия", "от", "к", "ко"}
_RANGE = {"по", "до", "-", "–", "—"}
_SKIP_BEFORE_NUM = {"с", "со", "от"}


@dataclass
class ScriptureRef:
    book: str
    chapter: int
    verse_from: int = 0   # 0 = whole chapter
    verse_to: int = 0
    error: str = ""


def _normalize(text: str) -> str:
    text = str(text or "").lower().replace("ё", "е")
    text = re.sub(r"(\d)\s*[:.,]\s*(\d)", r"\1 : \2", text)
    text = re.sub(r"(\d)\s*[-–—]\s*(\d)", r"\1 - \2", text)
    text = re.sub(r"[^\w\s:\-–—]", " ", text)
    return " ".join(text.split())


class ScriptureLibrary:
    def __init__(self, scripture_path: Path = SCRIPTURE_PATH, audio_dir: Path = AUDIO_DIR) -> None:
        self.scripture_path = Path(scripture_path)
        self.audio_dir = Path(audio_dir)
        self._doc: dict | None = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------ data
    @property
    def available(self) -> bool:
        return self.scripture_path.is_file()

    def _books(self) -> dict[str, dict]:
        with self._lock:
            if self._doc is None:
                self._doc = json.loads(self.scripture_path.read_text(encoding="utf-8"))
            return {b["code"]: b for b in self._doc["books"]}

    def verses(self, ref: ScriptureRef) -> list[dict]:
        chapter = self._books()[ref.book]["chapters"][ref.chapter - 1]["verses"]
        if not ref.verse_from:
            return chapter
        return [v for v in chapter if ref.verse_from <= v["v"] <= (ref.verse_to or ref.verse_from)]

    # ------------------------------------------------------------ parsing
    def _find_book(self, words: list[str]) -> tuple[str, int, int] | None:
        """(code, first word index, last word index) of the named book."""
        joined = " ".join(words)
        best = None
        known = self._books()
        for code, (full, abbr, ordinal) in _BOOKS.items():
            if code not in known:
                continue
            hits = []
            for stem in full:
                for match in re.finditer(r"(?:^|\s)(" + re.escape(stem) + r")\w*", joined):
                    start = joined[: match.start(1)].count(" ")
                    hits.append((start, start + stem.count(" ")))
            for stem in abbr:
                for i, word in enumerate(words[:-1]):
                    if word == stem and (words[i + 1].isdigit() or _word_number(words[i + 1])):
                        hits.append((i, i))
            for start, end in hits:
                found_ord, first, k = 0, start, start - 1
                while k >= 0 and start - k <= 4:
                    prev = words[k]
                    if prev in _BOOK_FILLER:
                        k -= 1
                        continue
                    if prev.isdigit() and int(prev) <= 4:
                        found_ord, first = int(prev), k
                    else:
                        parsed = _word_number(prev)
                        if parsed and parsed[1] == 1 and parsed[0] <= 4 and _is_ordinal(prev):
                            found_ord, first = parsed[0], k
                    break
                if not ordinal:
                    found_ord, first = 0, start
                elif found_ord != ordinal and not (found_ord == 0 and ordinal == 1 and code in {"ezr", "1jn"}):
                    continue
                score = (end - start + 1) * 10 + (5 if ordinal and found_ord else 0)
                if best is None or score > best[3]:
                    best = (code, first, end, score)
        return None if best is None else best[:3]

    def parse(self, text: str) -> ScriptureRef | None:
        if not self.available:
            return None
        norm = _normalize(text)
        words = norm.split()
        if not words:
            return None
        located = self._find_book(words)
        if located is None:
            return None
        code, b_first, b_last = located
        has_digits_ref = bool(re.search(r"\d+ : \d+", norm))
        has_marker = any(_MARK_CH.match(w) or _MARK_VS.match(w) for w in words)
        is_psalm = code == "psa"
        if not (_READ_VERBS.search(norm) or has_digits_ref or (has_marker and len(words) <= 12)):
            return None
        rest = [(i, w) for i, w in enumerate(words) if not (b_first <= i <= b_last)]
        # group consecutive number words into numbers
        nums: list[dict] = []
        i = 0
        while i < len(rest):
            idx, word = rest[i]
            if word.isdigit():
                nums.append({"v": int(word), "s": idx, "e": idx, "ord": False, "used": None})
                i += 1
                continue
            parsed = _word_number(word)
            if parsed is None:
                i += 1
                continue
            value, rank, start, last_rank, ordinal = 0, 4, idx, 4, False
            j = i
            while j < len(rest):
                jdx, w = rest[j]
                p = _word_number(w)
                if p is None or p[1] >= last_rank or (j > i and jdx != rest[j - 1][0] + 1):
                    break
                value += p[0]
                last_rank = p[1]
                ordinal = _is_ordinal(w)
                j += 1
            nums.append({"v": value, "s": start, "e": rest[j - 1][0], "ord": ordinal, "used": None})
            i = j
        if not nums:
            return None
        by_end = {n["e"]: n for n in nums}

        def after(index: int) -> dict | None:
            k = index + 1
            while k < len(words) and words[k] in _SKIP_BEFORE_NUM:
                k += 1
            return next((n for n in nums if n["s"] == k and n["used"] is None), None)

        chapter = verse = verse_to = part = 0
        offsets = self._books()[code].get("part_offsets")  # «Таинственный остров»: часть 2, глава 3 → 25
        # «15:3» / «15:3-6»
        match = re.search(r"(\d+) : (\d+)(?: - (\d+))?", norm)
        if match:
            chapter, verse = int(match.group(1)), int(match.group(2))
            verse_to = int(match.group(3) or 0)
        else:
            for k, word in enumerate(words):
                is_ch, is_vs = bool(_MARK_CH.match(word)), bool(_MARK_VS.match(word))
                if not (is_ch or is_vs):
                    continue
                before = by_end.get(k - 1)
                if before is not None and before["used"] is not None:
                    before = None
                nxt = after(k)
                pick = before if (before is not None and (before["ord"] or nxt is None)) else (nxt or before)
                if pick is None:
                    continue
                if is_ch and offsets and word.startswith("част") and not part:
                    pick["used"] = "part"
                    part = pick["v"]
                elif is_ch and not chapter:
                    pick["used"] = "ch"
                    chapter = pick["v"]
                elif is_vs and not verse:
                    pick["used"] = "vs"
                    verse = pick["v"]
                    tail = pick["e"] + 1
                    if tail < len(words) and words[tail] in _RANGE:
                        end = after(tail)
                        if end is not None:
                            end["used"] = "vs_to"
                            verse_to = end["v"]
            free = [n for n in nums if n["used"] is None]
            if is_psalm and not chapter:
                # «двадцать второй псалом», «псалом 22»
                near = [n for n in free if abs(n["s"] - b_last) <= 1 or abs(n["e"] - b_first) <= 1]
                if near:
                    near[0]["used"] = "ch"
                    chapter = near[0]["v"]
                    free = [n for n in nums if n["used"] is None]
            if not chapter and free:
                chapter = free.pop(0)["v"]
            if not verse and free:
                first = free.pop(0)
                verse = first["v"]
                tail = first["e"] + 1
                if free and (free[0]["s"] == tail + 1 and tail < len(words) and words[tail] in _RANGE):
                    verse_to = free.pop(0)["v"]
        book = self._books()[code]
        if offsets and part:
            if not chapter:
                chapter, part = 1, part  # «часть вторая» → её первая глава
            if 1 <= part <= len(offsets):
                chapter = offsets[part - 1] + chapter
        if not chapter and verse and len(book["chapters"]) == 1:
            chapter = 1
        if not chapter:
            return None
        if len(book["chapters"]) == 1 and not verse and chapter > 1:
            chapter, verse = 1, chapter  # «Послание Иуды, стих 3» / «Иуды 3»
        if chapter > len(book["chapters"]):
            unit = book.get("unit_plural", "глав")
            return ScriptureRef(code, chapter, error=f"В книге «{book['name']}» {len(book['chapters'])} {unit}, сэр.")
        count = len(book["chapters"][chapter - 1]["verses"])
        if verse > count:
            return ScriptureRef(code, chapter, verse, error=f"В этой главе {count} стихов, сэр.")
        if verse_to and verse_to < verse:
            verse_to = 0
        return ScriptureRef(code, chapter, verse, min(verse_to, count) if verse_to else 0)

    # ------------------------------------------------------------ output
    def label(self, ref: ScriptureRef) -> str:
        book = self._books()[ref.book]
        name = book["name"]
        if not ref.verse_from:
            return f"{name}, {book.get('unit', 'глава')} {ref.chapter}"
        tail = f"{ref.verse_from}-{ref.verse_to}" if ref.verse_to and ref.verse_to != ref.verse_from else f"{ref.verse_from}"
        return f"{name} {ref.chapter}:{tail}"

    def display_text(self, ref: ScriptureRef) -> str:
        """For the chat transcript: reference and the verses with numbers."""
        body = " ".join(f"{v['v']} {v['text']}" if ref.verse_from != ref.verse_to or not ref.verse_from else v["text"]
                        for v in self.verses(ref))
        return f"{self.label(ref)}. {body}"

    def spoken_text(self, ref: ScriptureRef) -> str:
        """Live-TTS fallback when the chapter audio is not generated yet."""
        text = " ".join(v["text"] for v in self.verses(ref))
        text = re.sub(r"\s*\[\d+\]", "", text).replace("[", "").replace("]", "")
        return " ".join(text.split())

    def chapter_files(self, ref: ScriptureRef) -> tuple[Path, Path] | None:
        book = self._books()[ref.book]
        folder = self.audio_dir / f"{book['order']:02d}_{ref.book}"
        stem = f"{ref.book}_{ref.chapter:03d}"
        ogg, meta = folder / f"{stem}.ogg", folder / f"{stem}.json"
        return (ogg, meta) if ogg.is_file() and meta.is_file() else None

    def audio_clip(self, ref: ScriptureRef) -> Path | None:
        """WAV of the requested verses (or the whole chapter) cut from the chapter OGG."""
        files = self.chapter_files(ref)
        if files is None:
            return None
        ogg, meta_path = files
        import numpy as np
        import soundfile as sf

        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        key = hashlib.sha1(f"{ogg.stat().st_mtime_ns}:{ref.book}:{ref.chapter}:{ref.verse_from}:{ref.verse_to}".encode()).hexdigest()[:16]
        CLIP_DIR.mkdir(parents=True, exist_ok=True)
        target = CLIP_DIR / f"{ref.book}_{ref.chapter:03d}_{key}.wav"
        if target.is_file():
            return target
        # libsndfile 1.0.x (jarvis_env) is fragile with long OGG buffers: decode in ~1 s blocks.
        blocks = []
        with sf.SoundFile(str(ogg)) as handle:
            rate = handle.samplerate
            while True:
                block = handle.read(rate, dtype="float32")
                if not len(block):
                    break
                blocks.append(block if block.ndim == 1 else block.mean(axis=1))
        audio = np.concatenate(blocks) if blocks else np.zeros(0, dtype="float32")
        if ref.verse_from:
            timing = {t["v"]: t for t in meta.get("verses", [])}
            first, last = timing.get(ref.verse_from), timing.get(ref.verse_to or ref.verse_from)
            if first is None or last is None:
                return None
            start = _snap_to_pause(audio, rate, first["start"])
            end = _snap_to_pause(audio, rate, last["end"])
            if end <= start:
                return None
            audio = audio[int(start * rate): int(end * rate)]
            fade = min(len(audio) // 4, int(rate * 0.02))
            if fade:
                audio[:fade] *= np.linspace(0, 1, fade, dtype="float32")
                audio[-fade:] *= np.linspace(1, 0, fade, dtype="float32")
        for old in sorted(CLIP_DIR.glob("*.wav"), key=lambda p: p.stat().st_mtime)[:-30]:
            try:
                old.unlink()
            except OSError:
                pass
        tmp = target.with_suffix(".tmp.wav")
        sf.write(str(tmp), audio, rate, subtype="PCM_16")
        tmp.replace(target)
        return target


def _snap_to_pause(audio, rate: int, at: float, window: float = 0.7) -> float:
    """Quietest 20 ms frame within ±window s of ``at`` (seconds)."""
    import numpy as np

    frame = max(1, int(rate * 0.02))
    lo = max(0, int((at - window) * rate))
    hi = min(len(audio), int((at + window) * rate))
    if hi - lo < frame * 2:
        return max(0.0, min(at, len(audio) / rate))
    part = audio[lo:hi]
    count = len(part) // frame
    energy = np.sqrt((part[: count * frame].reshape(count, frame) ** 2).mean(axis=1))
    quiet = float(energy.min())
    # among (almost) equally quiet frames take the one closest to the estimate
    candidates = np.where(energy <= quiet * 1.5 + 1e-4)[0]
    centre = (at * rate - lo) / frame
    best = candidates[np.argmin(np.abs(candidates - centre))]
    return (lo + best * frame + frame / 2) / rate


SCRIPTURE = ScriptureLibrary()
# «прочитай Таинственный остров, глава пятая», «почитай Робинзона, часть третья»
BOOKS = ScriptureLibrary(BOOKS_PATH, BOOKS_AUDIO_DIR)
