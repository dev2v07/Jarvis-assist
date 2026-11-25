"""Dialogue library: scripted reasoning that still asks, clarifies and follows up.

Voice 2.0 stage 5 (owner rule: Jarvis reasons, clarifies and asks questions
even offline, even in prepared scripts).  Reads the dialogue packs written by
the library thread (``data/Bible/.internal/sources/dialogue/*.json``, schema
``jarvis.dialogue/1``) - read-only, the other roots are not touched.

* ``entry(text)``      a node whose ``query_patterns`` match the user
                       (personality answers, diagnostics, everyday advice);
* ``follow_up(card)``  the follow-up question offered after a library card
                       (B1 ``branches`` + B2 ``branch_overrides``);
* ``reply(text, st)``  the user's answer to a node that expects yes/no or a
                       choice -> the next node, card or group; decided by a
                       local word list, never by a model;
* ``more(card)``       «подробнее» after a card.

Targets: ``card:<id>``, ``group:<group>``, ``node:<id>``, ``llm_or:<target>``
(let the model answer, otherwise the target), ``pending:...`` (not written
yet -> skipped).  Every turn resolves in microseconds.
"""

from __future__ import annotations

import json
import logging
import random
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger("jarvis.dialogue")

ROOT = Path(__file__).resolve().parents[2] / "data" / "Bible" / ".internal" / "sources" / "dialogue"
STATE_TTL_SECONDS = 120.0
STATE_TTL_TURNS = 3
MODE_TTL_SECONDS = 600.0           # a psychologist session tolerates long pauses
MODE_EXIT_GROUPS = ("psy.exit",)
EXIT = re.compile(r"^(?:стоп|хватит|выход|выйди из режима|выход из режима|закончим|давай закончим|"
                  r"завершим сессию|закончим сессию)\W*$")

YES = {"да", "ага", "угу", "конечно", "давай", "давайте", "хочу", "можно", "ок", "окей", "ладно",
       "естественно", "разумеется", "валяй", "расскажи", "продолжай", "подробнее", "да конечно"}
NO = {"нет", "не", "неа", "не надо", "не нужно", "не хочу", "хватит", "достаточно", "потом", "не сейчас",
      "нет спасибо", "спасибо не надо"}
MORE = re.compile(r"^(?:а\s+)?(?:подробнее|расскажи\s+подробнее|а\s+ещ[её]|ещ[её]\s+что[- ]нибудь|расскажи\s+ещ[её]|"
                  r"а\s+подробнее|можно\s+подробнее)\W*$")


# Words too generic to start a scripted branch on their own.
GENERIC_WORDS = {"вопрос", "вопросы", "слушай", "скажи", "расскажи", "помоги", "помощь", "привет", "да", "нет",
                 "ну", "так", "ладно", "хорошо", "окей", "давай"}


def norm(text: str) -> str:
    text = str(text or "").lower().replace("ё", "е")
    return " ".join(re.sub(r"[^\w\s-]", " ", text).split())


@dataclass
class DialogueState:
    node_id: str = ""
    expects: str = ""
    choices: dict = field(default_factory=dict)
    next: dict = field(default_factory=dict)
    card: str = ""
    turns_left: int = STATE_TTL_TURNS
    expires: float = 0.0
    mode: str = ""             # "psy_session": long-lived, owns free speech
    slot: str = ""             # the answer fills this session slot
    slots: dict = field(default_factory=dict)

    def alive(self, now: float) -> bool:
        if self.mode:
            return now < self.expires
        return bool(self.expects) and self.turns_left > 0 and now < self.expires


@dataclass
class DialogueReply:
    text: str
    node_id: str = ""
    audio_key: str = ""
    state: DialogueState | None = None
    llm_hint: str = ""        # set when the model should answer (llm_or:)
    card: str = ""
    command: str = ""         # command:<id> target (game, reminder)


class DialogueLibrary:
    def __init__(self, root: Path = ROOT, knowledge=None, lite_only: bool | None = None) -> None:
        self.root = Path(root)
        self.knowledge = knowledge
        self._lite_only = lite_only
        self._lock = threading.Lock()
        self._loaded_mtime = -1.0
        self.nodes: dict[str, dict] = {}
        self.groups: dict[str, list[dict]] = {}
        self.branches: dict[str, dict] = {}
        self.short_titles: dict[str, str] = {}
        self.risk_lexicon: list[tuple[str, str]] = []   # (level, phrase)
        self.risk_route = "group:psy.safety.check"
        self.risk_route_direct = "group:psy.safety.check"
        self._patterns: list[tuple[str, dict]] = []

    # -- loading --------------------------------------------------------------
    def _load(self) -> None:
        files = sorted(self.root.glob("*.json"))
        mtime = max((path.stat().st_mtime for path in files), default=0.0)
        if mtime == self._loaded_mtime:
            return
        nodes, groups, branches, titles, patterns = {}, {}, {}, {}, []
        overrides: dict[str, dict] = {}
        lexicon: list[tuple[str, str]] = []
        fu_overrides: list[tuple[str, dict]] = []
        for path in files:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as error:
                logger.warning("dialogue.pack_unreadable file=%s error=%s", path.name, type(error).__name__)
                continue
            for node in data.get("nodes") or []:
                if not node.get("id") or not node.get("text"):
                    continue
                nodes[node["id"]] = node
                groups.setdefault(node.get("group") or node["id"], []).append(node)
                for phrase in node.get("query_patterns") or []:
                    key = norm(phrase)
                    if key:
                        patterns.append((key, node))
            for branch in data.get("branches") or []:
                if branch.get("card_ref"):
                    branches[branch["card_ref"]] = dict(branch)
            raw_overrides = data.get("branch_overrides") or {}
            if isinstance(raw_overrides, dict):
                overrides.update(raw_overrides)
            else:  # list of partial branches keyed by card_ref
                for patch in raw_overrides:
                    if isinstance(patch, dict) and patch.get("card_ref"):
                        overrides[patch["card_ref"]] = patch
            titles.update(data.get("short_titles") or {})
            raw_lexicon = data.get("risk_lexicon") or []
            if isinstance(raw_lexicon, dict):  # {"direct": [...], "indirect": [...]}
                for level, items in raw_lexicon.items():
                    lexicon.extend((str(level), str(item)) for item in items or [] if item)
            else:
                lexicon.extend(("indirect", str(item)) for item in raw_lexicon if item)
            for item in data.get("fu_answer_overrides") or []:
                if isinstance(item, dict) and item.get("node"):
                    fu_overrides.append((str(item["node"]), item.get("next")))
            if data.get("risk_route"):
                self.risk_route = str(data["risk_route"])
            if data.get("risk_route_direct"):
                self.risk_route_direct = str(data["risk_route_direct"])
        for ref, patch in overrides.items():
            if ref in branches and isinstance(patch, dict):
                branches[ref].update(patch)
        # Later packs refine earlier ones (B3 > B2 > B1): files load in name
        # order, so each pack's fu_answer_overrides replace `next` of nodes.
        for node_id, new_next in fu_overrides:
            node = nodes.get(node_id)
            if node is not None and isinstance(new_next, dict):
                node["next"] = dict(new_next)
                node.setdefault("expects", "yes_no" if {"yes", "no"} & set(new_next) else "choice")
                if node.get("expects") in {None, "", "none"}:
                    node["expects"] = "yes_no" if {"yes", "no"} & set(new_next) else "choice"
        patterns.sort(key=lambda item: -len(item[0]))  # longest phrase wins
        self.nodes, self.groups, self.branches, self.short_titles, self._patterns = nodes, groups, branches, titles, patterns
        self.risk_lexicon = lexicon
        self._loaded_mtime = mtime

    def ensure_loaded(self) -> None:
        with self._lock:
            self._load()

    def _lite_ok(self, node: dict) -> bool:
        if node.get("lite", True):
            return True
        lite_only = self._lite_only
        if lite_only is None:
            try:
                from services.edition_service import feature_allowed

                return feature_allowed("knowledge_library")
            except Exception:  # noqa: BLE001
                return True
        return not lite_only

    # -- resolution -------------------------------------------------------------
    def _state_for(self, node: dict, card: str = "", previous: DialogueState | None = None) -> DialogueState | None:
        expects = str(node.get("expects") or "")
        mode = str(node.get("mode") or (previous.mode if previous else "") or "")
        if mode and str(node.get("group") or "").startswith(MODE_EXIT_GROUPS):
            mode = ""
        if expects not in {"yes_no", "choice", "slot", "free"}:
            return None
        if expects in {"slot", "free"} and not mode and not node.get("next"):
            return None
        return DialogueState(node_id=node.get("id", ""), expects=expects, choices=dict(node.get("choices") or {}),
                             next=dict(node.get("next") or {}), card=card, mode=mode,
                             slot=str(node.get("slot") or ""),
                             slots=dict(previous.slots) if previous else {},
                             expires=time.monotonic() + (MODE_TTL_SECONDS if mode else STATE_TTL_SECONDS))

    def _reply_from_node(self, node: dict, card: str = "", previous: DialogueState | None = None) -> DialogueReply:
        text = str(node["text"])
        if "{" in text:
            values = dict(previous.slots) if previous else {}
            values.update(self.memory_values())
            try:
                text = text.format(**values)
            except (KeyError, IndexError, ValueError):
                text = ""
        return DialogueReply(text=text, node_id=node.get("id", ""), audio_key=node.get("audio_key", ""),
                             state=self._state_for(node, card, previous), card=card)

    @staticmethod
    def memory_values() -> dict:
        """Values for {templates}: last psychologist session etc."""
        try:
            from services.psy_sessions import PSY_SESSIONS

            return PSY_SESSIONS.template_values()
        except Exception:  # noqa: BLE001
            return {}

    def card_text(self, card: str) -> str:
        node = self.nodes.get(f"card.{card}.fu_answer")
        if node:
            return str(node["text"])
        if self.knowledge is not None:
            try:
                row = self.knowledge.get(card) or self.knowledge.get(card.split(":", 1)[-1])
                if row:
                    return str(row.get("answer") or row.get("text") or "")
            except Exception:  # noqa: BLE001
                return ""
        return ""

    def resolve(self, target: str, card: str = "", previous: DialogueState | None = None) -> DialogueReply | None:
        target = str(target or "")
        if not target or target.startswith("pending:"):
            return None
        if target.startswith("command:"):
            return DialogueReply(text="", command=target[len("command:"):], card=card)
        if target.startswith("llm_or:"):
            fallback = self.resolve(target[len("llm_or:"):], card)
            return DialogueReply(text=fallback.text if fallback else "", llm_hint="continue",
                                 node_id=fallback.node_id if fallback else "", card=card)
        if target.startswith("group:"):
            variants = [node for node in self.groups.get(target[6:], []) if self._lite_ok(node)]
            random.shuffle(variants)
            for node in variants:  # a template variant without values is skipped
                reply = self._reply_from_node(node, card, previous)
                if reply.text:
                    return reply
            return None
        if target.startswith("node:"):
            node = self.nodes.get(target[5:])
            return self._reply_from_node(node, card, previous) if node and self._lite_ok(node) else None
        if target.startswith("card:"):
            ref = target[5:]
            answer = self.nodes.get(f"card.{ref}.fu_answer")
            if answer is not None and answer.get("next") and self._lite_ok(answer):
                # B3 deep branches: the follow-up answer asks its own next
                # question («Рассказать ещё глубже?» -> node:deep.<id>.l3).
                return self._reply_from_node(answer, ref, previous)
            text = self.card_text(ref)
            if not text:
                return None
            reply = DialogueReply(text=text, card=ref)
            branch = self.branches.get(ref)
            if branch and branch.get("follow_up") and not str((branch.get("next") or {}).get("yes", "")).startswith("pending:"):
                reply.text = f"{text} {branch['follow_up']}"
                reply.state = DialogueState(expects="yes_no", next=dict(branch.get("next") or {}), card=ref,
                                            expires=time.monotonic() + STATE_TTL_SECONDS)
            return reply
        node = self.nodes.get(target)
        return self._reply_from_node(node, card, previous) if node and self._lite_ok(node) else None

    # -- public API -------------------------------------------------------------
    def entry(self, text: str) -> DialogueReply | None:
        """A scripted node for this utterance (exact or contained phrase)."""
        self.ensure_loaded()
        key = norm(text)
        if not key:
            return None
        candidates = [node for phrase, node in self._patterns if phrase == key and phrase not in GENERIC_WORDS]
        if not candidates:
            # A phrase inside a longer utterance counts only when it has
            # several words: a single word («температура», «энергия») inside
            # «какая температура завтра» is a different question.
            candidates = [node for phrase, node in self._patterns
                          if " " in phrase and len(phrase) >= 8
                          and re.search(r"(?:^|\s)" + re.escape(phrase) + r"(?:\s|$)", key)]
        candidates = [node for node in candidates if self._lite_ok(node)]
        if not candidates:
            # Meaning-tolerant match: character trigrams survive Russian
            # endings and small slips («что бы приготовить», «голова болит»).
            node = self._fuzzy(key)
            candidates = [node] if node is not None and self._lite_ok(node) else []
        if not candidates:
            return None
        group = candidates[0].get("group") or candidates[0]["id"]
        variants = [node for node in candidates if (node.get("group") or node["id"]) == group]
        return self._reply_from_node(random.choice(variants))

    @staticmethod
    def _grams(text: str) -> dict[str, int]:
        padded = f"  {text}  "
        grams: dict[str, int] = {}
        for index in range(len(padded) - 2):
            gram = padded[index:index + 3]
            grams[gram] = grams.get(gram, 0) + 1
        return grams

    def _fuzzy(self, key: str, threshold: float = 0.62) -> dict | None:
        """Best query pattern by trigram cosine (no model, offline, ~ms)."""
        import math

        if len(key) < 6 or " " not in key:
            return None
        query = self._grams(key)
        query_norm = math.sqrt(sum(v * v for v in query.values()))
        stems = {word[:4] for word in key.split() if len(word) >= 3}
        best, best_score = None, 0.0
        for phrase, node in self._patterns:
            if len(phrase) < 6 or " " not in phrase:
                continue
            # Every meaningful word of the pattern must be present in some
            # form: «расскажи о себе» must not answer «расскажи о погоде».
            if any(word[:4] not in stems for word in phrase.split() if len(word) >= 4):
                continue
            grams = self._grams(phrase)
            dot = sum(count * grams.get(gram, 0) for gram, count in query.items())
            if not dot:
                continue
            score = dot / (query_norm * math.sqrt(sum(v * v for v in grams.values())))
            if score > best_score:
                best, best_score = node, score
        return best if best_score >= threshold else None

    def follow_up(self, card: str) -> DialogueReply | None:
        """The question Jarvis asks after telling card ``card`` (if any)."""
        self.ensure_loaded()
        branch = self.branches.get(str(card or ""))
        if not branch or not branch.get("follow_up"):
            return None
        if str((branch.get("next") or {}).get("yes", "")).startswith("pending:"):
            return None
        return DialogueReply(text=str(branch["follow_up"]), card=card,
                             state=DialogueState(expects="yes_no", next=dict(branch.get("next") or {}), card=card,
                                                 expires=time.monotonic() + STATE_TTL_SECONDS))

    def more(self, card: str) -> DialogueReply | None:
        self.ensure_loaded()
        node = self.nodes.get(f"card.{card}.more")
        return self._reply_from_node(node, card) if node else None

    @staticmethod
    def classify(text: str, state: DialogueState) -> str | None:
        """Map the user's answer to a key of ``state.next`` (local, instant)."""
        key = norm(text)
        if not key:
            return None
        words = set(key.split())
        if state.choices:
            best, best_hits = None, 0
            for choice, cues in state.choices.items():
                hits = sum(1 for cue in cues or [] if norm(cue) and (norm(cue) in words or norm(cue) in key))
                if hits > best_hits:
                    best, best_hits = choice, hits
            if best is not None:
                return best
        if state.expects == "yes_no":
            if key in NO or (words & {"нет", "неа"}) or key.startswith(("не надо", "не нужно", "не хочу")):
                return "no"
            if key in YES or (words & {"да", "ага", "угу", "конечно", "давай", "хочу"}) or MORE.match(key):
                return "yes"
        return None

    def reply(self, text: str, state: DialogueState | None) -> DialogueReply | None:
        """Continue a scripted branch; ``None`` = not an answer to it."""
        if state is None or not state.alive(time.monotonic()):
            return None
        self.ensure_loaded()
        key = norm(text)
        if state.card and MORE.match(key):
            more = self.more(state.card)
            if more:
                return more
        if state.mode and EXIT.match(key):
            self._save_session(state)
            return self.resolve("group:psy.exit", state.card) or DialogueReply(
                text="Хорошо, сэр. Заканчиваем. Я рядом, если понадоблюсь.")
        if state.slot:
            state.slots[state.slot] = str(text).strip()
        choice = self.classify(text, state)
        if choice is None and state.expects in {"slot", "free"}:
            choice = "default"
        if choice is None:
            return None
        target = state.next.get(choice) or state.next.get("default")
        if not target:
            return None
        reply = self.resolve(target, state.card, state)
        exiting = str(target).startswith("group:psy.exit")
        if reply is not None and state.mode and not exiting and reply.state is None and not reply.command:
            # Inside a session a node without its own question keeps the
            # session open: free speech goes back to the session.
            reply.state = DialogueState(expects="free", mode=state.mode, slots=dict(state.slots),
                                        next={"default": "llm_or:group:psy.listen"},
                                        expires=time.monotonic() + MODE_TTL_SECONDS)
        if reply is not None and state.mode and exiting:
            reply.state = None
            self._save_session(state)
        return reply

    @staticmethod
    def _save_session(state: DialogueState) -> None:
        try:
            from services.psy_sessions import PSY_SESSIONS

            PSY_SESSIONS.save(state.slots)
        except Exception:  # noqa: BLE001
            pass


DIALOGUE = DialogueLibrary()
