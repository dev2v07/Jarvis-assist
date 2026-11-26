"""Build the CLASSICS dialogue pack (Robinson Crusoe, The Mysterious Island) from a compact text file.

    python backend/voice_engine/build_classics_compact.py <compact.txt> <out.json>

Format (lines starting with «##» are comments):

    @@ id | Topic title | rob|isl | pattern; pattern
    ABOUT: ...
    OPINION: ...
    CHOICE <key> [stem; stem]: answer      (one or more; a single «any» = free answer)
    OTHER: ...
    READ: rob | #9                          (or empty: no «read this episode» offer)
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

BOOK = {"rob": ("Робинзон Крузо", "Даниэль Дефо"), "isl": ("Таинственный остров", "Жюль Верн")}
YES = ["да", "ага", "давай", "хочу", "конечно", "можно", "угу", "скажи", "расскажи", "прочти", "читай"]
NO = ["нет", "не надо", "потом", "не сейчас", "хватит"]
# bare titles and short forms («таинственный остров», «поговорим о робинзоне») land on the book menu
MENU_EXTRA = {
    "rob": ["робинзон крузо", "поговорим о робинзоне", "обсудим робинзона", "поговорим о робинзоне крузо"],
    "isl": ["таинственный остров", "поговорим о таинственном острове", "обсудим таинственный остров жюля верна"],
}
RESERVED = {"about", "opinion", "other", "close", "any", "menu", "more"}
TAGS = ["books", "classics", "personal"]
MENU_HINT = ("Классика: «Робинзон Крузо» и «Таинственный остров». Обращение «сэр», на вы. Перевод в общественном "
             "достоянии, короткие цитаты можно. Высказывать своё мнение, спорить, спрашивать, как понимает собеседник.")


def audio_key(text: str) -> str:
    return hashlib.sha1(" ".join(text.split()).strip().encode()).hexdigest()


def node(node_id: str, kind: str, text: str, *, expects: str = "free", choices=None, next_=None,
         patterns=None, hint: str = MENU_HINT, book: dict | None = None) -> dict:
    item = {
        "kind": kind, "expects": expects, "choices": choices, "next": next_, "query_patterns": patterns,
        "tags": list(TAGS), "llm_hint": hint, "lite": False, "personal": True,
        "status": "DRAFT", "audio_status": "AUDIO_PENDING", "id": node_id, "group": node_id, "text": text,
    }
    if book is not None:
        item["book"] = book
    item["audio_key"] = audio_key(text)
    return item


def yes_no(yes: str, no: str) -> dict:
    return {"choices": {"yes": list(YES), "no": list(NO)}, "next_": {"yes": yes, "no": no}, "expects": "yes_no"}


def parse(text: str) -> list[dict]:
    topics, cur = [], None
    for line_no, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("##"):
            continue
        if line.startswith("@@"):
            parts = [p.strip() for p in line[2:].split("|")]
            if len(parts) != 4:
                sys.exit(f"line {line_no}: header needs 4 fields")
            if parts[2] not in BOOK:
                sys.exit(f"line {line_no}: unknown book code {parts[2]!r}")
            cur = {"id": parts[0], "topic": parts[1], "code": parts[2],
                   "patterns": [p.strip() for p in parts[3].split(";") if p.strip()], "choices": [], "read": None}
            topics.append(cur)
            continue
        if cur is None:
            sys.exit(f"line {line_no}: text before first @@")
        m = re.match(r"CHOICE (\w+) \[([^\]]*)\]:\s*(.+)$", line)
        if m:
            stems = [s.strip() for s in m.group(2).split(";") if s.strip() and s.strip() != "."]
            cur["choices"].append((m.group(1), stems, m.group(3).strip()))
            continue
        m = re.match(r"READ:\s*(.*)$", line)
        if m:
            value = m.group(1).strip()
            if value and re.search(r"\d", value):  # «READ: isl |» without a number = no offer
                r = re.fullmatch(r"(\w+)\s*\|\s*#?\s*(\d+)", value)
                if not r or r.group(1) not in BOOK:
                    sys.exit(f"line {line_no}: bad READ {value!r}")
                cur["read"] = (r.group(1), int(r.group(2)))
            continue
        m = re.match(r"(ABOUT|OPINION|OTHER):\s*(.+)$", line)
        if not m:
            sys.exit(f"line {line_no}: unknown line {line[:40]!r}")
        cur[m.group(1).lower()] = m.group(2).strip()
    for t in topics:
        for field in ("about", "opinion", "other"):
            if not t.get(field):
                sys.exit(f"{t['id']}: missing {field.upper()}")
        if not t["choices"]:
            sys.exit(f"{t['id']}: no CHOICE")
    return topics


def topic_nodes(t: dict) -> list[dict]:
    g = f"classics.{t['id']}"
    title, author = BOOK[t["code"]]
    hint = (f"{author}, «{title}», тема «{t['topic']}». Обращение «сэр», на вы. Перевод в общественном достоянии, "
            "короткие цитаты можно. Высказывать своё мнение, спорить, спрашивать, как понимает собеседник.")
    close = {"default": f"llm_or:group:{g}.close"}
    yn = yes_no(f"group:{g}.opinion", f"group:classics.{t['code']}.more")
    out = [node(f"{g}.about", "answer", t["about"], expects=yn["expects"], choices=yn["choices"], next_=yn["next_"],
                patterns=t["patterns"], hint=hint, book={"author": author, "title": title, "topic": t["topic"]})]
    if len(t["choices"]) == 1 and t["choices"][0][0] == "any":
        out.append(node(f"{g}.opinion", "followup", t["opinion"], next_={"default": f"llm_or:group:{g}.any"}, hint=hint))
        out.append(node(f"{g}.any", "followup", t["choices"][0][2], next_=dict(close), hint=hint))
    else:
        suffix = {key: (f"{key}_answer" if key in RESERVED else key) for key, _, _ in t["choices"]}
        nxt = {key: f"group:{g}.{suffix[key]}" for key, _, _ in t["choices"]}
        nxt["default"] = f"llm_or:group:{g}.other"
        out.append(node(f"{g}.opinion", "followup", t["opinion"], expects="choice",
                        choices={key: stems for key, stems, _ in t["choices"]}, next_=nxt, hint=hint))
        for key, _, answer in t["choices"]:
            out.append(node(f"{g}.{suffix[key]}", "followup", answer, next_=dict(close), hint=hint))
    out.append(node(f"{g}.other", "followup", t["other"], next_=dict(close), hint=hint))
    if t["read"]:
        code, num = t["read"]
        yn = yes_no(f"command:bible.read:{code}.{num}", f"group:classics.{t['code']}.more")
        out.append(node(f"{g}.close", "confirm", "Хотите, я прочту вам этот эпизод из книги, сэр?",
                        expects=yn["expects"], choices=yn["choices"], next_=yn["next_"], hint=hint))
    else:
        yn = yes_no("group:classics.menu.list", "group:classics.menu.bye")
        out.append(node(f"{g}.close", "confirm", "Поговорим ещё о какой-нибудь книге, сэр?",
                        expects=yn["expects"], choices=yn["choices"], next_=yn["next_"], hint=hint))
    return out


def book_nodes(code: str, topics: list[dict]) -> list[dict]:
    title, author = BOOK[code]
    names = "; ".join(t["topic"] for t in topics if t["code"] == code)
    surname = author.split()[-1].lower()
    yn = yes_no(f"group:classics.{code}.menu", "group:classics.menu.bye")
    return [
        node(f"classics.{code}.menu", "answer",
             f"«{title}», с удовольствием, сэр. Могу поговорить о любом эпизоде: {names}. С чего начнём? "
             "А могу просто прочитать книгу с начала.",
             next_={"default": f"llm_or:group:classics.{code}.menu"},
             patterns=[f"поговорим о книге {title.lower()}", f"обсудим {title.lower()}", f"{title.lower()} {surname}"]
                     + MENU_EXTRA.get(code, [])),
        node(f"classics.{code}.more", "confirm", f"Хорошо, сэр. Обсудим другой эпизод из книги «{title}»?",
             expects=yn["expects"], choices=yn["choices"], next_=yn["next_"]),
    ]


def common_nodes() -> list[dict]:
    return [
        node("classics.menu.list", "answer",
             "У меня с собой «Робинзон Крузо» и «Таинственный остров». О какой книге поговорим, сэр?",
             next_={"default": "llm_or:group:classics.menu.list"},
             patterns=["поговорим о книгах", "обсудим книгу", "робинзон или таинственный остров"]),
        node("classics.menu.bye", "answer", "Хорошо, сэр. Книги никуда не денутся, вернёмся, когда захотите.",
             expects="none"),
    ]


def main() -> int:
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    src, out_path = Path(sys.argv[1]), Path(sys.argv[2])
    if not src.is_absolute():
        src = ROOT / src
    if not out_path.is_absolute():
        out_path = ROOT / out_path
    topics = parse(src.read_text(encoding="utf-8"))
    nodes = common_nodes()
    for code in BOOK:
        nodes.extend(book_nodes(code, topics))
    for t in topics:
        nodes.extend(topic_nodes(t))
    ids = [n["id"] for n in nodes]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        sys.exit(f"duplicate node ids: {dup}")
    targets = {t.split("group:", 1)[1] for n in nodes for t in (n["next"] or {}).values() if "group:" in t}
    missing = targets - set(ids)
    if missing:
        sys.exit(f"dangling next targets: {sorted(missing)}")
    doc = {
        "schema": "jarvis.dialogue/1", "pack": "CLASSICS", "batch": "CL1",
        "title": "Робинзон Крузо и Таинственный остров: размышления", "created": "2026-11-26",
        "personal": True, "lite": False,
        "notes": "Личная библиотека владельца. Переводы в общественном достоянии (Шишмарёва; Марко Вовчок), "
                 "тексты книг: sources/personal/books/books.json. command:bible.read:<rob|isl>.<N> читает часть/главу "
                 "(scripture_service, BOOKS).",
        "nodes": nodes,
    }
    tmp = out_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(out_path)
    texts = {n["audio_key"]: n["text"] for n in nodes}
    print(f"topics={len(topics)} nodes={len(nodes)} unique_texts={len(texts)} "
          f"chars={sum(len(n['text']) for n in nodes)} unique_chars={sum(map(len, texts.values()))}")
    print(f"written {out_path.relative_to(ROOT) if out_path.is_relative_to(ROOT) else out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
