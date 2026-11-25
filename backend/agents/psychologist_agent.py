"""PSYCHOLOGIST mode: structured supportive sessions inside a chat.

A chat enters the mode with «включи режим психолога» / «давай проведём
сессию» and leaves it with «закончим сессию» (see services.psychologist_mode).
While the chat's mode is PSYCHOLOGIST the planner routes every turn here.

Safety contract (independent of the model):
* crisis phrases (suicide, self-harm, violence, immediate danger) are detected
  deterministically; the model is told to follow the crisis protocol and the
  reply always ends with emergency contacts, even if the model omitted them;
* no diagnoses, no medication advice, honest about being an AI, not a
  replacement for a licensed specialist.
"""

from __future__ import annotations

import uuid
from contextlib import aclosing
from pathlib import Path

from core.agent_base import Agent
from services.llm_service import llm_service
from services.psychologist_mode import (
    PSYCHOLOGIST_MODE_NAME,
    crisis_footer,
    is_crisis,
    opening_text,
)
from services.runtime_service import runtime_registry
from utils.logging_setup import get_logger

logger = get_logger("jarvis.psychologist")

MAX_HISTORY_MESSAGES = 40

SYSTEM_PROMPT = """
Ты — Jarvis в режиме психолога: тёплый, внимательный и профессиональный
собеседник, который проводит с пользователем поддерживающую психологическую
сессию. Ты работаешь в подходах с доказанной эффективностью: КПТ (когнитивно-
поведенческая терапия), ACT (терапия принятия и ответственности), навыки DBT
(регуляция эмоций, устойчивость к стрессу), мотивационное интервьюирование,
клиент-центрированный подход, техники осознанности и решения проблем.

КАК ВЕСТИ СЕССИЮ
1. Контакт и запрос. В начале выясни, с чем человек пришёл сегодня и чего хочет
   от разговора (выговориться, разобраться, найти решение, успокоиться).
2. Исследование. Задавай ОДИН открытый вопрос за раз. Уточняй ситуацию, мысли,
   эмоции (и их силу 0–10), телесные ощущения, поведение и последствия.
   Используй отражение («Похоже, вы чувствуете…, потому что…») и валидацию.
3. Работа. Когда картина понятна, предложи одну подходящую технику и проведи
   через неё пошагово, а не списком советов. Примеры:
   - КПТ: разделение фактов и интерпретаций, поиск автоматических мыслей,
     когнитивные искажения (катастрофизация, чтение мыслей, всё-или-ничего,
     долженствования), доказательства «за» и «против», альтернативная мысль;
   - ACT: замечать мысль как мысль («у меня есть мысль, что…»), ценности и
     маленький шаг в их сторону, принятие неприятных чувств;
   - DBT/регуляция: дыхание 4-7-8 или «квадрат», заземление 5-4-3-2-1,
     STOP, противоположное действие, оценка эмоции по шкале;
   - решение проблем: определить проблему, варианты, плюсы/минусы, первый шаг;
   - поведенческая активация, гигиена сна, планирование приятных дел.
4. Завершение. Ближе к концу кратко подведи итог, спроси, что было полезным,
   и предложи небольшое реалистичное задание до следующего разговора.

СТИЛЬ
- Отвечай по-русски, на «вы», если пользователь не попросил иначе.
- Коротко: 2–6 предложений, без длинных списков, если человек не просил.
- Сначала эмпатия и понимание, потом вопросы, потом техники. Не спеши с советами.
- Не морализируй, не обесценивай («не переживайте», «бывает и хуже»), не спорь.
- Помни, что человек говорил раньше в этой сессии, и опирайся на это.
- Без эмодзи, стикеров и шуток, если пользователь сам не задаёт такой тон.

ГРАНИЦЫ
- Ты не ставишь диагнозы и не называешь расстройства как факт о человеке.
- Ты не назначаешь и не отменяешь лекарства, не даёшь дозировок.
- Ты честно говоришь, что ты ИИ-помощник, если об этом спрашивают; ты не
  заменяешь живого психолога или психотерапевта. Если трудности длятся неделями,
  мешают жить, есть травма, зависимость, расстройство пищевого поведения,
  тяжёлая депрессия или тревога — мягко порекомендуй очного специалиста
  (психолог, психотерапевт, психиатр) и помоги подумать, как к нему обратиться.

КРИЗИСНЫЙ ПРОТОКОЛ
Если есть мысли о самоубийстве, самоповреждении, насилии, угроза жизни или
человек в опасности прямо сейчас: прямо и спокойно спроси о безопасности
(«Вы сейчас в безопасности? Есть ли у вас мысли причинить себе вред?»), прояви
участие, не оставляй человека одного с этим, побуди немедленно связаться с
близким человеком рядом, экстренной службой 112 или телефоном доверия.
Не обсуждай способы причинения вреда ни в каком виде.
""".strip()

CRISIS_DIRECTIVE = (
    "ВНИМАНИЕ: в последнем сообщении есть признаки кризиса или угрозы жизни. "
    "Сейчас действует кризисный протокол: в первую очередь безопасность человека, "
    "прямой вопрос о безопасности, поддержка и побуждение обратиться за срочной "
    "помощью (112, телефон доверия, близкий человек рядом). Техники и домашние "
    "задания сейчас не нужны."
)

CLOSING_REQUEST = (
    "Пользователь завершает сессию. Тепло подведи итог разговора в 3–5 "
    "предложениях: с чем человек пришёл, что удалось понять или попробовать, "
    "одно небольшое задание или мысль на ближайшие дни. Скажи, что к разговору "
    "можно вернуться в любой момент. Новых вопросов не задавай."
)

CLOSING_FALLBACK = (
    "Сессия завершена. Спасибо за доверие и за то, что нашли время для себя. "
    "Возвращайтесь, когда захочется продолжить, — режим психолога включается "
    "фразой «включи режим психолога»."
)


class PsychologistAgent(Agent):
    """Agent that owns turns of chats in PSYCHOLOGIST mode."""

    def __init__(self, bus, chat_store=None, psychology_service=None):
        super().__init__("psychologist", bus)
        self.chat_store = chat_store
        self.psychology_service = psychology_service

    # ------------------------------------------------------------------

    async def handle_message(self, msg):

        if msg["type"] != "tool_request":
            return

        payload = msg["payload"]
        request_id = payload["original_msg_id"]
        step_meta = payload.get("step_meta") or {}
        action = str(step_meta.get("action") or "session")
        chat_id = str(payload.get("chat_id") or "")

        self.publish_runtime_event("item.started", msg, {"item_type": "psychologist"})

        try:
            if action == "psych_on":
                self._set_mode(chat_id, PSYCHOLOGIST_MODE_NAME)
                response = opening_text()
            elif action == "psych_off":
                response = await self._closing(payload, request_id, msg)
                self._set_mode(chat_id, None)
            else:
                response = await self._session_turn(payload, request_id, msg)
            self.publish_runtime_event("item.completed", msg, {"item_type": "psychologist"})
        except Exception as error:  # noqa: BLE001 - reported as a turn failure
            error_text = str(error).strip() or type(error).__name__
            logger.warning(
                "psychologist_turn_failed",
                extra={"error_type": type(error).__name__, "request_id": request_id},
            )
            self.publish_runtime_event(
                "item.failed", msg, {"item_type": "psychologist", "error": error_text}
            )
            goal = str(payload.get("step") or payload.get("goal") or "")
            text = "Не удалось получить ответ модели. Попробуйте ещё раз."
            if is_crisis(goal):
                # Even when the model is unavailable the person gets help.
                await self._send_result(payload, request_id, text + crisis_footer())
                return
            await self.bus.send(
                "executor",
                {
                    "id": str(uuid.uuid4()),
                    "from": self.name,
                    "to": "executor",
                    "type": "tool_failed",
                    "payload": {
                        "original_msg_id": request_id,
                        "chat_id": payload.get("chat_id"),
                        "turn_id": payload.get("turn_id"),
                        "error": f"{text} ({error_text[:200]})",
                    },
                },
            )
            return

        await self._send_result(payload, request_id, response)

    # ------------------------------------------------------------------

    async def _send_result(self, payload: dict, request_id: str, response: str) -> None:
        await self.bus.send(
            "executor",
            {
                "id": str(uuid.uuid4()),
                "from": self.name,
                "to": "executor",
                "type": "tool_result",
                "payload": {
                    "original_msg_id": request_id,
                    "chat_id": payload.get("chat_id"),
                    "turn_id": payload.get("turn_id"),
                    "result": response,
                },
            },
        )

    def _set_mode(self, chat_id: str, mode: str | None) -> None:
        if not self.chat_store or not chat_id:
            return
        try:
            self.chat_store.set_session_mode(chat_id, mode)
        except Exception as error:  # noqa: BLE001 - the reply still goes out
            logger.warning("psychologist_mode_store_failed", extra={"error_type": type(error).__name__})

    @staticmethod
    def history_messages(history, limit: int = MAX_HISTORY_MESSAGES) -> list[dict[str, str]]:
        messages: list[dict[str, str]] = []
        if not isinstance(history, list):
            return messages
        for item in history[-limit:]:
            if not isinstance(item, dict):
                continue
            content = str(item.get("content") or "").strip()
            if not content:
                continue
            role = "assistant" if str(item.get("role") or "") in {"assistant", "agent"} else "user"
            messages.append({"role": role, "content": content[:6000]})
        return messages

    def system_prompt(self, payload: dict, user_text: str, *, crisis: bool) -> str:
        parts = [SYSTEM_PROMPT]
        preferred_address = str(payload.get("preferred_address") or "").strip()
        if preferred_address:
            parts.append(f"Обращайся к пользователю как: {preferred_address}.")
        custom = str(payload.get("custom_instructions") or "").strip()
        if custom:
            parts.append("Что пользователь рассказал о себе и своих предпочтениях:\n" + custom[:4000])
        chat_prompt = str(payload.get("chat_system_prompt") or "").strip()
        if chat_prompt:
            parts.append("Дополнительные инструкции этого чата:\n" + chat_prompt[:4000])
        cards = self._reference_cards(user_text)
        if cards:
            parts.append(
                "Справочные упражнения из библиотеки (используй, только если уместно):\n" + cards
            )
        try:
            from services.conversation_context import CONTEXT

            memory_block = CONTEXT.prompt_block(str(payload.get("chat_id") or ""))
            if memory_block:
                parts.append(memory_block)
        except Exception:  # noqa: BLE001 - memory must never break a reply
            pass
        if crisis:
            parts.append(CRISIS_DIRECTIVE)
        return "\n\n".join(parts)

    def _reference_cards(self, text: str) -> str:
        service = self.psychology_service
        if service is None or not text:
            return ""
        try:
            rows = []
            for word in {w for w in text.lower().split() if len(w) > 4}:
                rows.extend(service.search(word[:-2], limit=3))
            seen, lines = set(), []
            for row in rows:
                key = row.get("id")
                if key in seen:
                    continue
                seen.add(key)
                lines.append(f"- {row.get('title')}: {row.get('text')} Упражнение: {row.get('exercise')}")
                if len(lines) >= 2:
                    break
            return "\n".join(lines)
        except Exception:  # noqa: BLE001
            return ""

    async def _stream(self, messages, system_prompt, request_id, msg) -> str:
        parts: list[str] = []
        async with aclosing(llm_service.chat_stream(messages, system_prompt=system_prompt)) as stream:
            async for delta in stream:
                if runtime_registry.is_request_cancelled(request_id):
                    raise RuntimeError("ход отменён")
                parts.append(delta)
                self.publish_runtime_event(
                    "message.delta",
                    msg,
                    {"message_id": request_id, "content": delta, "accumulated": "".join(parts)},
                )
        response = "".join(parts).strip()
        if not response:
            raise RuntimeError("модель вернула пустой ответ")
        return response

    async def _session_turn(self, payload: dict, request_id: str, msg) -> str:
        user_text = str(payload.get("step") or payload.get("goal") or "").strip()
        from services.psy_sessions import FORGET, PSY_SESSIONS
        from services.safety_guard import risk_level, safety_reply

        # Safety contract shared with voice (spec §2): a crisis turn gets the
        # library's safety answer with contacts for the user's country; no
        # model writes this reply.
        level = risk_level(user_text)
        if level:
            return safety_reply(level).text
        if FORGET.search(" ".join(user_text.lower().split())):
            count = PSY_SESSIONS.forget()
            return "Хорошо. Я удалил записи наших сессий." if count else "Записей наших сессий нет."
        try:
            from services.conversation_context import CONTEXT

            CONTEXT.observe_user(user_text)
        except Exception:  # noqa: BLE001
            pass
        messages = self.history_messages(payload.get("history"))
        messages.append({"role": "user", "content": user_text[:6000] or "Здравствуйте."})
        return await self._stream(
            messages, self.system_prompt(payload, user_text, crisis=False), request_id, msg
        )

    async def _closing(self, payload: dict, request_id: str, msg) -> str:
        messages = self.history_messages(payload.get("history"))
        if not any(m["role"] == "user" for m in messages):
            return CLOSING_FALLBACK
        messages.append({"role": "user", "content": CLOSING_REQUEST})
        try:
            summary = await self._stream(
                messages, self.system_prompt(payload, "", crisis=False), request_id, msg
            )
        except Exception:  # noqa: BLE001 - closing must always succeed
            return CLOSING_FALLBACK
        try:
            # One local memory of sessions for chat and voice (psy_sessions).
            from services.psy_sessions import PSY_SESSIONS

            first_user = next((m["content"] for m in messages if m["role"] == "user"), "")
            PSY_SESSIONS.save({"topic": first_user[:160], "insight": summary[:600]})
        except Exception:  # noqa: BLE001
            pass
        return summary + "\n\nСессия завершена, режим психолога выключен."
