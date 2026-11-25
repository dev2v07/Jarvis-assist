"""Live step-by-step voice guidance over Knowledge Library topics (Voice Mode).

After Jarvis answers from the library (a recipe, a tale, a lesson...), that
answer becomes the *active topic* of the voice conversation.  Then:

* "давай сделаем / по шагам / что сначала / с чего начать" -> step 1;
* "дальше / готово / что потом" -> next step; "повтори"; "назад";
* "какой шаг", "что нужно / какие ингредиенты", "хватит / закончили";
* any other question ("а почему против волокон?") goes to the model with the
  active topic and current step as context (see ``context_prompt``), so the
  conversation keeps its thread instead of starting over.

Steps come from the card's ``steps`` list; a card without one is split into
sentences, so every library topic can be walked through.  Recipes can also be
found by ingredient: "у меня есть грудка, что приготовить?".
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

SESSION_TTL_SECONDS = 30 * 60


def _norm(text: str) -> str:
    value = " ".join(str(text or "").lower().replace("ё", "е").split())
    value = re.sub(r"^(?:джарвис|jarvis)[,.!?;:\s]+", "", value)
    value = re.sub(r"[,.!?;:]+", " ", value)
    return " ".join(value.split())


def split_steps(text: str) -> list[str]:
    """Sentence-level steps for a card that has no explicit step list."""
    text = re.sub(r"^Сказка «[^»]+»\.\s*", "", str(text or "").strip())
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    steps: list[str] = []
    for sentence in sentences:
        # Keep very short sentences attached to the previous step.
        if steps and len(sentence) < 40:
            steps[-1] += " " + sentence
        else:
            steps.append(sentence)
    return steps


@dataclass
class GuidedSession:
    topic_id: str
    title: str
    answer: str
    steps: list[str]
    ingredients: list[str] = field(default_factory=list)
    story: bool = False
    index: int = -1  # -1: topic told, steps not started yet
    updated_at: float = field(default_factory=time.monotonic)

    @property
    def started(self) -> bool:
        return self.index >= 0


START = re.compile(
    r"(?:ну\s+)?(?:хорошо|ок|окей|ладно|отлично|да)?[,\s]*"
    r"(?:давай(?:те)?\s+(?:сделаем|готовить|приготовим|начнем|начинать|по\s+шагам|разберем|попробуем)"
    r"|давай(?:те)?|да|ага|конечно|поехали|начинаем|начнем|веди\s+по\s+шагам|по\s+шагам"
    r"|(?:а\s+)?что\s+(?:надо|нужно|делать)?\s*(?:сначала|в\s+первую\s+очередь)"
    r"|с\s+чего\s+(?:начать|начнем|начинаем)"
    r"|(?:да[,\s]+)?(?:проведи|расскажи)\s+по\s+шагам)"
    r"(?:\s+(?:что\s+(?:надо|нужно)\s+сначала|что\s+сначала))?"
)
NEXT = re.compile(
    r"(?:а\s+)?(?:дальше|далее|что\s+дальше|что\s+потом|а\s+потом|потом\s+что|следующ\w*(?:\s+шаг)?"
    r"|готово|сделал\w*|сделано|есть|все\s+сделал\w*|продолжай|продолжи|едем\s+дальше|и\s+дальше)"
)
REPEAT = re.compile(r"(?:повтори\w*|еще\s+раз|не\s+расслышал\w*|что\s+ты\s+сказал)(?:\s+шаг)?")
BACK = re.compile(r"(?:назад|предыдущ\w*(?:\s+шаг)?|вернись\s+назад|шаг\s+назад)")
WHICH = re.compile(r"(?:какой\s+(?:сейчас\s+)?шаг|на\s+каком\s+мы\s+шаге|сколько\s+(?:еще\s+)?шагов)")
INGREDIENTS = re.compile(r"(?:а\s+)?(?:что\s+(?:нам\s+)?(?:нужно|надо|понадобится)|какие\s+ингредиенты|из\s+чего|продукты)")
STOP = re.compile(r"(?:хватит|стоп|закончили|закончим|все\s+спасибо|спасибо\s+все|отмена|не\s+надо)")

INGREDIENT_QUERY = re.compile(
    r"(?:у\s+меня\s+(?:есть|осталась|остался|осталось|лежит)|есть)\s+(.+?)"
    r"(?:[,.]?\s*(?:что|чего)\s+(?:бы\s+)?(?:приготовить|сделать|сварить|пожарить|можно\s+приготовить).*)$"
    r"|(?:что\s+(?:можно\s+)?приготовить\s+(?:из|с)\s+)(.+)$"
)


ORDINALS = {
    "перв": 0, "один": 0, "1": 0, "втор": 1, "два": 1, "2": 1, "трет": 2, "три": 2, "3": 2,
    "четверт": 3, "4": 3, "последн": -1,
}


class GuidedSessionService:
    """One active topic per voice chat; deterministic step navigation."""

    def __init__(self) -> None:
        self._sessions: dict[str, GuidedSession] = {}
        self._offers: dict[str, tuple[float, list[dict]]] = {}

    # -- choice between several offered items ("первый", "давай курицу") ------

    def offer(self, chat_id: str, options: list[dict]) -> None:
        self._offers[str(chat_id or "")] = (time.monotonic(), list(options))

    def choose(self, chat_id: str, text: str) -> dict | None:
        created, options = self._offers.get(str(chat_id or ""), (0.0, []))
        if not options or time.monotonic() - created > SESSION_TTL_SECONDS:
            return None
        g = _norm(text)
        if len(g.split()) > 8:
            return None
        chosen = None
        for stem, index in ORDINALS.items():
            if re.search(rf"(?:^|\s){stem}\w*(?:\s|$)", g):
                chosen = options[index] if -len(options) <= index < len(options) else None
                break
        if chosen is None:
            words = [w[:5] for w in re.findall(r"[а-я]+", g) if len(w) >= 4
                     and w not in {"давай", "давайте", "рецепт", "хочу", "можно", "пожалуйста"}]
            for option in options:
                title = _norm(option.get("topic") or option.get("title") or "")
                if words and all(w in title for w in words):
                    chosen = option
                    break
        if chosen is not None:
            self._offers.pop(str(chat_id or ""), None)
        return chosen

    # -- lifecycle ---------------------------------------------------------

    def get(self, chat_id: str) -> GuidedSession | None:
        session = self._sessions.get(str(chat_id or ""))
        if session is None:
            return None
        if time.monotonic() - session.updated_at > SESSION_TTL_SECONDS:
            self._sessions.pop(str(chat_id or ""), None)
            return None
        return session

    def clear(self, chat_id: str | None = None) -> None:
        if chat_id is None:
            self._sessions.clear()
            self._offers.clear()
        else:
            self._sessions.pop(str(chat_id), None)
            self._offers.pop(str(chat_id), None)

    def remember(self, chat_id: str, knowledge: dict, card: dict | None = None) -> GuidedSession | None:
        """Make a delivered library answer the active topic."""
        answer = str(knowledge.get("answer") or "").strip()
        if not answer:
            return None
        card = card or {}
        steps = [str(s).strip() for s in card.get("steps") or [] if str(s).strip()]
        if not steps and len(answer) > 300 and not str(knowledge.get("source") or knowledge.get("kind") or "").startswith("encyclopedia"):
            # Long material (tale, lesson) can be walked through sentence by
            # sentence; a short joke or fact only keeps the topic context.
            steps = split_steps(answer)
        details = str(card.get("details") or knowledge.get("details") or "").strip()
        session = GuidedSession(
            topic_id=str(knowledge.get("parent_id") or knowledge.get("id") or ""),
            title=str(knowledge.get("title") or card.get("title") or "тема"),
            answer=answer + (" Подробнее: " + details if details else ""),
            steps=steps,
            ingredients=[str(i) for i in card.get("ingredients") or []],
            story=bool(card.get("story") or knowledge.get("story")),
        )
        self._sessions[str(chat_id or "")] = session
        return session

    # -- navigation ----------------------------------------------------------

    @staticmethod
    def _step_text(session: GuidedSession) -> str:
        if session.story:
            last = session.index + 1 >= len(session.steps)
            text = session.steps[session.index]
            return text + (" Вот и сказке конец, сэр." if last else " Продолжить?")
        number = session.index + 1
        total = len(session.steps)
        prefix = "Сначала" if number == 1 else ("И последний шаг" if number == total else f"Шаг {number}")
        text = session.steps[session.index]
        tail = " Скажите «дальше», когда будете готовы." if number < total else " Готово, сэр! Приятного аппетита." if session.ingredients else " Это всё, сэр."
        return f"{prefix}: {text}{tail}"

    def handle(self, chat_id: str, text: str) -> str | None:
        """Return a spoken reply for a navigation phrase, or None."""
        session = self.get(chat_id)
        if session is None or not session.steps:
            return None
        g = _norm(text)
        if not g or len(g.split()) > 10:
            return None
        session.updated_at = time.monotonic()
        if STOP.fullmatch(g):
            self.clear(chat_id)
            return "Хорошо, сэр, закончили. Обращайтесь, если что."
        if WHICH.fullmatch(g):
            if not session.started:
                return f"Мы ещё не начали, сэр. Всего шагов: {len(session.steps)}. Скажите «давай по шагам»."
            return f"Шаг {session.index + 1} из {len(session.steps)}: {session.steps[session.index]}"
        if INGREDIENTS.fullmatch(g) and session.ingredients:
            return "Понадобится: " + ", ".join(session.ingredients) + "."
        if START.fullmatch(g) and not session.started:
            session.index = 0
            intro = ""
            if session.ingredients:
                intro = "Отлично, сэр, готовим. Понадобится: " + ", ".join(session.ingredients) + ". "
            return intro + self._step_text(session)
        if NEXT.fullmatch(g) or (START.fullmatch(g) and session.started):
            if not session.started:
                session.index = 0
                return self._step_text(session)
            if session.index + 1 >= len(session.steps):
                self.clear(chat_id)
                return "Это был последний шаг, сэр. Всё готово."
            session.index += 1
            return self._step_text(session)
        if REPEAT.fullmatch(g) and session.started:
            return self._step_text(session)
        if BACK.fullmatch(g) and session.started:
            session.index = max(0, session.index - 1)
            return self._step_text(session)
        return None

    def context_prompt(self, chat_id: str) -> str:
        """System-prompt addition so free questions stay on the active topic."""
        session = self.get(chat_id)
        if session is None:
            return ""
        current = ""
        if session.started:
            current = f" Сейчас идёт шаг {session.index + 1} из {len(session.steps)}: {session.steps[session.index]}"
        return (
            f" Текущая тема разговора: «{session.title}». Материал из библиотеки: {session.answer[:1500]}."
            f"{current} Если вопрос пользователя относится к этой теме, отвечай в её контексте,"
            " коротко и по делу, как живой помощник, который ведёт человека по шагам."
        )

    # -- ingredient search -----------------------------------------------------

    @staticmethod
    def ingredient_query(text: str) -> str | None:
        match = INGREDIENT_QUERY.fullmatch(_norm(text))
        if not match:
            return None
        value = (match.group(1) or match.group(2) or "").strip(" ,.")
        value = re.sub(r"^(?:курин\w+\s+)?", "", value) if value.startswith("курин") and len(value.split()) > 1 else value
        return value or None

    @staticmethod
    def match_recipes(ingredient: str, recipes: list[dict]) -> list[dict]:
        words = [w for w in re.findall(r"[а-яa-z]+", _norm(ingredient)) if len(w) >= 3]
        if not words:
            return []
        stems = [w[:5] if len(w) > 5 else w[:-1] if len(w) > 3 else w for w in words]
        found = []
        for recipe in recipes:
            haystack = _norm(" ".join([str(recipe.get("title", ""))] + [str(i) for i in recipe.get("ingredients") or []]))
            if all(stem in haystack for stem in stems):
                found.append(recipe)
        return found


GUIDED_SESSIONS = GuidedSessionService()
