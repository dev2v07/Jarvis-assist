"""Build the personal books library (jarvis.scripture/1) from the raw texts.

Robinson Crusoe has no chapters in this translation: its text is cut into reading
«parts» of at most PART_CHARS characters on paragraph boundaries. The Mysterious
Island keeps its 62 chapters (numbered through, 22 + 20 + 20); «часть N, глава M»
is resolved with ``part_offsets`` by ScriptureLibrary.

    python backend/voice_engine/build_personal_books.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BOOKS_DIR = ROOT / "data/Bible/.internal/sources/personal/books"
RAW = BOOKS_DIR / "raw"
OUT = BOOKS_DIR / "books.json"
PART_CHARS = 12000

ORD_F = {
    1: "первая", 2: "вторая", 3: "третья", 4: "четвертая", 5: "пятая", 6: "шестая", 7: "седьмая",
    8: "восьмая", 9: "девятая", 10: "десятая", 11: "одиннадцатая", 12: "двенадцатая",
    13: "тринадцатая", 14: "четырнадцатая", 15: "пятнадцатая", 16: "шестнадцатая",
    17: "семнадцатая", 18: "восемнадцатая", 19: "девятнадцатая", 20: "двадцатая",
}


def ordinal_f(n: int) -> str:
    if n in ORD_F:
        return ORD_F[n]
    if 20 < n < 30:
        return f"двадцать {ORD_F[n - 20]}"
    raise ValueError(n)


def paragraphs(text: str) -> list[str]:
    lines = [ln for ln in text.splitlines() if not ln.lstrip().startswith("##")]
    text = "\n".join(lines)
    blocks = [b for b in re.split(r"\n\s*\n", text) if b.strip()]
    if len(blocks) < 5:
        blocks = [ln for ln in lines if ln.strip()]
    return [" ".join(b.split()) for b in blocks]


def build_robinson() -> dict:
    raw = (RAW / "robinson/robinson_crusoe_shishmareva.txt").read_text(encoding="utf-8")
    body, _, notes = raw.partition("## Примечания")
    paras = paragraphs(body)
    parts: list[list[str]] = []
    cur: list[str] = []
    size = 0
    for p in paras:
        if cur and size + len(p) > PART_CHARS:
            parts.append(cur)
            cur, size = [], 0
        cur.append(p)
        size += len(p)
    if cur:
        parts.append(cur)
    chapters = [
        {"c": n, "title": f"Часть {n}.", "verses": [{"v": i, "text": t} for i, t in enumerate(chunk, 1)]}
        for n, chunk in enumerate(parts, 1)
    ]
    last = chapters[-1]["verses"]
    last.append({
        "v": len(last) + 1,
        "editorial": True,
        "text": "На этом перевод обрывается. В оригинале Дефо дальше коротко рассказывает, что жена Робинзона "
                "умерла, а в тысяча шестьсот девяносто четвёртом году он снова ушёл в плавание, побывал на своём "
                "острове и обещал рассказать об этом в следующей книге.",
    })
    return {
        "order": 1, "code": "rob", "name": "Робинзон Крузо", "author": "Даниэль Дефо",
        "translator": "М. А. Шишмарёва (1902), ред. 1935", "unit": "часть", "unit_plural": "частей",
        "notes": paragraphs(notes), "chapters": chapters,
    }


def build_island() -> dict:
    files = sorted((RAW / "mysterious_island").glob("p*_ch*.txt"), key=lambda f: int(re.search(r"_ch(\d+)", f.name).group(1)))
    chapters = []
    in_part: dict[int, int] = {}
    for f in files:
        m = re.fullmatch(r"p(\d)_ch(\d+)\.txt", f.name)
        part, num = int(m.group(1)), int(m.group(2))
        lines = f.read_text(encoding="utf-8").splitlines()
        head_part, head_ch, summary = lines[0].strip(), lines[1].strip(), lines[2].strip()
        in_part[part] = in_part.get(part, 0) + 1
        k = in_part[part]
        expected = f"Глава {ordinal_f(k)}"
        if head_ch.lower().replace("ё", "е") != expected.lower():
            sys.exit(f"{f.name}: header «{head_ch}» != «{expected}»")
        if not head_part.lower().startswith(f"часть {ordinal_f(part)}"):
            sys.exit(f"{f.name}: part header «{head_part}»")
        title = f"Часть {ordinal_f(part)}. {expected}." if k == 1 else f"{expected}."
        chapters.append({
            "c": num, "part": part, "chapter_in_part": k, "title": title, "summary": summary,
            "verses": [{"v": i, "text": t} for i, t in enumerate(paragraphs("\n".join(lines[3:])), 1)],
        })
    nums = [c["c"] for c in chapters]
    if nums != list(range(1, len(nums) + 1)):
        sys.exit(f"island chapters not consecutive: {nums}")
    offsets, total = [], 0
    for part in sorted(in_part):
        offsets.append(total)
        total += in_part[part]
    if offsets != [0, 22, 42]:
        sys.exit(f"unexpected part offsets {offsets}")
    return {
        "order": 2, "code": "isl", "name": "Таинственный остров", "author": "Жюль Верн",
        "translator": "Марко Вовчок (1875), поздняя редакция", "part_offsets": offsets, "chapters": chapters,
    }


def main() -> int:
    books = [build_robinson(), build_island()]
    doc = {"schema": "jarvis.scripture/1", "personal": True, "lite": False, "books": books}
    tmp = OUT.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(OUT)
    for b in books:
        verses = [v for c in b["chapters"] for v in c["verses"]]
        chars = sum(len(v["text"]) for v in verses)
        print(f"{b['code']}: {len(b['chapters'])} {b.get('unit_plural', 'глав')}, {len(verses)} абзацев, {chars} знаков")
    print(f"written {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
