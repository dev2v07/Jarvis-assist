"""Build the Knowledge Library encyclopedia module from batch_*.py files.

    python backend/voice_engine/encyclopedia/build_encyclopedia.py

* every ``wiki``/``extra`` source URL is requested; a card is VERIFIED only
  when at least one source answers HTTP 200 (unreachable URLs are dropped);
* ``replaces`` must point at an existing legacy offline topic with the same
  title — those legacy topics are then hidden from search (not deleted);
* generated audio is kept when the spoken text did not change;
* readable copies are written to data/Bible/library/Encyclopedia/<category>.md.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import time
from pathlib import Path
from urllib.parse import quote

import requests

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
OUT = ROOT / "data/Bible/.internal/sources/knowledge3/encyclopedia/catalog.json"
OFFLINE = ROOT / "data/Bible/.internal/sources/offline_knowledge/catalog.json"
VIEW_DIR = ROOT / "data/Bible/library/Encyclopedia"
URL_CACHE = HERE / ".url_check_cache.json"
HEADERS = {"User-Agent": "JarvisLibraryBuilder/1.0 (local knowledge library source check)"}


def load_batches() -> list[dict]:
    cards = []
    for path in sorted(HERE.glob("batch_*.py")):
        spec = importlib.util.spec_from_file_location(path.stem, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for card in module.CARDS:
            cards.append({**card, "_batch": path.stem})
    return cards


def check_urls(urls: list[str], cache: dict) -> list[str]:
    ok = []
    for url in urls:
        if url not in cache:
            try:
                response = requests.get(url, headers=HEADERS, timeout=15, allow_redirects=True)
                cache[url] = response.status_code
            except requests.RequestException:
                cache[url] = 0
            time.sleep(0.2)
        if cache[url] == 200:
            ok.append(url)
    return ok


def slug(card: dict) -> str:
    if card.get("new_id"):
        return "enc:new:" + card["new_id"]
    return "enc:" + card["replaces"].replace("offline_", "").split("_topic_")[0]


def main() -> int:
    offline = json.loads(OFFLINE.read_text(encoding="utf-8"))
    titles = {t["id"]: t["title"] for t in offline["topics"]}
    cache = json.loads(URL_CACHE.read_text(encoding="utf-8")) if URL_CACHE.exists() else {}
    old_items = {}
    if OUT.exists():
        old_items = {i["id"]: i for i in json.loads(OUT.read_text(encoding="utf-8")).get("items", [])}
    items, problems = [], []
    for card in load_batches():
        if card.get("new_id"):
            card = {**card, "replaces": ""}
        elif titles.get(card["replaces"]) != card["title"]:
            problems.append(f"{card['replaces']}: title mismatch ({titles.get(card['replaces'])!r} != {card['title']!r})")
            continue
        urls = [w if str(w).startswith("http") else f"https://ru.wikipedia.org/wiki/{quote(w)}"
                for w in card.get("wiki", [])] + list(card.get("extra", []))
        sources = check_urls(urls, cache)
        status = "VERIFIED" if sources else "SOURCE_REVIEW"
        if card.get("retired"):
            status = "RETIRED"  # legacy placeholder without real content: hidden, not served
        elif card.get("original_fiction"):
            sources = ["Оригинальная история Jarvis (авторский текст, не факт)"]
            status = "VERIFIED"
        elif not sources:
            problems.append(f"{card.get('new_id') or card['replaces']}: no reachable source")
        spoken = f"{card.get('answer', '')} {card.get('follow_up', '')}".strip()
        title = card["title"].rstrip("?")
        patterns = sorted({card["title"].lower().rstrip("?"), *[k.lower() for k in card.get("keys", [])],
                           *[f"расскажи про {k.lower()}" for k in card.get("keys", [])[:2]],
                           *[f"что такое {k.lower()}" for k in card.get("keys", [])[:1] if not k.lower().startswith(("что", "как", "почему"))]})
        item = {
            "id": slug(card),
            "replaces": card["replaces"],
            "title": title,
            "topic": (card.get("keys") or [title])[0],
            "category": card["category"],
            "summary": card.get("answer", "")[:160],
            "query_patterns": patterns,
            "answer": spoken,
            "text": spoken,
            "details": card.get("details", ""),
            "follow_up": card.get("follow_up", ""),
            "steps": card.get("steps", []),
            "sources": sources,
            "status": status,
            "story": bool(card.get("original_fiction")),
            "verification": "Текст написан заново; источник проверен на доступность при сборке",
            "audio_status": "AUDIO_PENDING",
        }
        previous = old_items.get(item["id"])
        if previous and previous.get("audio_status") == "AUDIO_READY" and previous.get("answer") == spoken:
            item["audio_status"] = "AUDIO_READY"
            item["audio_path"] = previous.get("audio_path")
        items.append(item)
    URL_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    catalog = {
        "version": 1, "module": "encyclopedia", "voice_only": True,
        "updated_at": time.strftime("%Y-%m-%d"),
        "copyright_policy": "Тексты написаны заново своими словами; источники указаны ссылками.",
        "items": items,
    }
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(OUT)
    write_views(items)
    verified = sum(i["status"] == "VERIFIED" for i in items)
    print(f"cards={len(items)} verified={verified} problems={len(problems)}")
    for problem in problems:
        print("  PROBLEM", problem)
    return 0 if not problems else 1


def write_views(items: list[dict]) -> None:
    VIEW_DIR.mkdir(parents=True, exist_ok=True)
    by_category: dict[str, list[dict]] = {}
    for item in items:
        by_category.setdefault(item["category"], []).append(item)
    for category, cards in by_category.items():
        lines = [f"# {category}", "",
                 "Карточки библиотеки Jarvis (только Voice Mode). Jarvis отвечает коротко, предлагает продолжение, "
                 "по шагам ведёт там, где есть шаги, и отвечает на уточняющие вопросы с учётом темы.", ""]
        for card in cards:
            lines += [f"## {card['title']}", "", "Запросы: " + ", ".join(f"«{p}»" for p in card["query_patterns"]), "",
                      card["answer"], ""]
            if card.get("details"):
                lines += ["Подробнее: " + card["details"], ""]
            if card.get("steps"):
                lines += ["**Шаги:**", ""] + [f"{n}. {s}" for n, s in enumerate(card["steps"], 1)] + [""]
            lines += ["Источники: " + ", ".join(card["sources"]), f"Статус: {card['status']}", ""]
        safe = category.replace(" ", "_")
        (VIEW_DIR / f"{safe}.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
