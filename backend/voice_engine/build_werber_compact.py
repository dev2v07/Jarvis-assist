"""Build the WERBER dialogue pack (jarvis.dialogue/1) from a compact text file.

Input blocks (data/Bible/.internal/sources/personal/drafts/werber_compact.txt):

    @@ id | title | year | cycle | pattern; pattern
    ABOUT: ...
    OPINION: ...
    CHOICE <key> [stem; stem]: answer      (one or more; a single «any» = free answer)
    OTHER: ...

    python backend/voice_engine/build_werber_compact.py
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "data/Bible/.internal/sources/personal/drafts/werber_compact.txt"
OUT = ROOT / "data/Bible/.internal/sources/dialogue/pack_werber_books.json"

YES = ["да", "ага", "давай", "хочу", "конечно", "можно", "угу", "скажи", "расскажи"]
NO = ["нет", "не надо", "потом", "не сейчас", "хватит"]
RESERVED = {"about", "opinion", "other", "close", "any"}
MENU_HINT = ("Бернар Вербер: обсуждение книг. Обращение «сэр», на вы. Книги под авторским правом: "
             "не цитировать, не пересказывать подробно главы, только идеи и своё мнение. Спорить можно.")


def audio_key(text: str) -> str:
    return hashlib.sha1(" ".join(text.split()).strip().encode()).hexdigest()


def node(node_id: str, kind: str, text: str, *, expects: str = "free", choices=None, next_=None,
         patterns=None, hint: str = MENU_HINT, book: dict | None = None) -> dict:
    item = {
        "kind": kind, "expects": expects, "choices": choices, "next": next_, "query_patterns": patterns,
        "tags": ["books", "werber", "personal"], "llm_hint": hint, "lite": False, "personal": True,
        "status": "DRAFT", "audio_status": "AUDIO_PENDING", "id": node_id, "group": node_id, "text": text,
    }
    if book is not None:
        item["book"] = book
    item["audio_key"] = audio_key(text)
    return item


def parse(text: str) -> list[dict]:
    books, cur = [], None
    for line_no, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("@@"):
            parts = [p.strip() for p in line[2:].split("|")]
            if len(parts) != 5:
                sys.exit(f"line {line_no}: header needs 5 fields")
            cur = {"id": parts[0], "title": parts[1], "year": int(parts[2]), "cycle": parts[3] or None,
                   "patterns": [p.strip() for p in parts[4].split(";") if p.strip()], "choices": []}
            books.append(cur)
            continue
        if cur is None:
            sys.exit(f"line {line_no}: text before first @@")
        m = re.match(r"CHOICE (\w+) \[([^\]]*)\]:\s*(.+)$", line)
        if m:
            stems = [s.strip() for s in m.group(2).split(";") if s.strip() and s.strip() != "."]
            cur["choices"].append((m.group(1), stems, m.group(3).strip()))
            continue
        m = re.match(r"(ABOUT|OPINION|OTHER):\s*(.+)$", line)
        if not m:
            sys.exit(f"line {line_no}: unknown line {line[:40]!r}")
        cur[m.group(1).lower()] = m.group(2).strip()
    for b in books:
        for field in ("about", "opinion", "other"):
            if not b.get(field):
                sys.exit(f"{b['id']}: missing {field.upper()}")
        if not b["choices"]:
            sys.exit(f"{b['id']}: no CHOICE")
    return books


def book_nodes(b: dict) -> list[dict]:
    g = f"werber.{b['id']}"
    hint = (f"Вербер «{b['title']}». Обращение «сэр», на вы. Книга под авторским правом: не цитировать, "
            "не пересказывать подробно главы, только идеи и своё мнение. Спорить можно.")
    close = {"default": f"llm_or:group:{g}.close"}
    out = [node(f"{g}.about", "answer", b["about"] + " Хотите, скажу, что я о ней думаю?", expects="yes_no",
                choices={"yes": list(YES), "no": list(NO)},
                next_={"yes": f"group:{g}.opinion", "no": "group:werber.menu.more"}, patterns=b["patterns"],
                hint=hint, book={"author": "Бернар Вербер", "title": b["title"], "year": b["year"], "cycle": b["cycle"]})]
    if len(b["choices"]) == 1 and b["choices"][0][0] == "any":
        out.append(node(f"{g}.opinion", "followup", b["opinion"], next_={"default": f"llm_or:group:{g}.any"}, hint=hint))
        out.append(node(f"{g}.any", "followup", b["choices"][0][2], next_=dict(close), hint=hint))
    else:
        # a choice key equal to a fixed node name («other» in «Мы, боги») gets its own node id
        suffix = {key: (f"{key}_answer" if key in RESERVED else key) for key, _, _ in b["choices"]}
        nxt = {key: f"group:{g}.{suffix[key]}" for key, _, _ in b["choices"]}
        nxt["default"] = f"llm_or:group:{g}.other"
        out.append(node(f"{g}.opinion", "followup", b["opinion"], expects="choice",
                        choices={key: stems for key, stems, _ in b["choices"]}, next_=nxt, hint=hint))
        for key, _, answer in b["choices"]:
            out.append(node(f"{g}.{suffix[key]}", "followup", answer, next_=dict(close), hint=hint))
    out.append(node(f"{g}.other", "followup", b["other"], next_=dict(close), hint=hint))
    out.append(node(f"{g}.close", "confirm", "Обсудим ещё какую-нибудь книгу Вербера?", expects="yes_no",
                    choices={"yes": list(YES), "no": list(NO)},
                    next_={"yes": "group:werber.menu.list", "no": "group:werber.menu.bye"}, hint=hint))
    return out


def menu_nodes() -> list[dict]:
    return [
        node("werber.menu.enter", "answer",
             "Бернар Вербер, с удовольствием, сэр. Могу рассказать о любой его книге и поспорить о ней: "
             "от «Муравьёв» и «Танатонавтов» до кошачьей трилогии. С какой начнём?",
             next_={"default": "llm_or:group:werber.menu.list"},
             patterns=["вербер", "бернар вербер", "книги вербера", "поговорим о вербере", "обсудим вербера"]),
        node("werber.menu.list", "followup",
             "Есть трилогия о муравьях, цикл о танатонавтах, ангелах и богах, детективы о Лукреции и Исидоре, "
             "«Третье человечество», кошачья трилогия, цикл о Рене Толедано и отдельные романы. Назовите книгу, сэр.",
             next_={"default": "llm_or:group:werber.menu.list"}),
        node("werber.menu.more", "confirm", "Хорошо, сэр. Хотите, расскажу о другой книге Вербера?", expects="yes_no",
             choices={"yes": list(YES), "no": list(NO)},
             next_={"yes": "group:werber.menu.list", "no": "group:werber.menu.bye"}),
        node("werber.menu.bye", "answer", "Хорошо, сэр. Если захотите вернуться к Верберу, я рядом.", expects="none"),
    ]


def main() -> int:
    books = parse(SRC.read_text(encoding="utf-8"))
    nodes = menu_nodes()
    for b in books:
        nodes.extend(book_nodes(b))
    ids = [n["id"] for n in nodes]
    if len(ids) != len(set(ids)):
        sys.exit("duplicate node ids")
    targets = {t.split("group:", 1)[1] for n in nodes for t in (n["next"] or {}).values() if "group:" in t}
    missing = targets - set(ids)
    if missing:
        sys.exit(f"dangling next targets: {sorted(missing)}")
    doc = {
        "schema": "jarvis.dialogue/1", "pack": "WERBER", "batch": "WB1",
        "title": "Бернар Вербер: пересказы и обсуждения", "created": "2026-11-26", "personal": True, "lite": False,
        "notes": "Личная библиотека владельца. Книги под авторским правом: только собственные пересказы и мнения "
                 "Jarvis, без цитат. Источник фактов: аннотации fantlab.ru.",
        "nodes": nodes,
    }
    tmp = OUT.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(OUT)
    chars = sum(len(n["text"]) for n in nodes)
    print(f"books={len(books)} nodes={len(nodes)} chars={chars} unique_texts={len({n['audio_key'] for n in nodes})}")
    print(f"written {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
