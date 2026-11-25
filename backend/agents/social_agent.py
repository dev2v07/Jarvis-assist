from __future__ import annotations

import uuid
from contextlib import aclosing

from core.agent_base import Agent
from services.llm_service import llm_service
from services.runtime_service import runtime_registry
from utils.logging_setup import get_logger

logger = get_logger("jarvis.social")

# Kolobok names with their meaning; the chat renders only names from the
# bundled Mail.Ru Agent pack (frontend/assets/CHAT/stickers/mailru/koloboks).
AGENT_MULT_HINTS = (
    "smile (улыбка)", "biggrin (широкая улыбка)", "lol (смех)", "rofl (катается от смеха)",
    "wink (подмигивает)", "cool (крутой, в очках)", "yes (да!)", "good (класс)",
    "yahoo (ура)", "dance (танцует)", "i_am_so_happy (счастье)", "blush (смущение)",
    "air_kiss (воздушный поцелуй)", "give_rose (цветок)", "give_heart (сердце)",
    "hi (привет)", "bye2 (пока)", "sorry (извини)", "pardon (упс)", "scratch_one-s_head (задумался)",
    "unknown (не знаю)", "sad (грусть)", "cry (плачет)", "shok (шок)", "wacko1 (с ума сойти)",
    "crazy (безумие)", "mocking (дразнит)", "diablo (хитрый чертёнок)", "girl_angel (ангел)",
    "bomb (бомба)", "gamer (геймер)", "music (музыка)", "drinks (тост)",
)


class SocialAgent(Agent):

    def __init__(self, bus):
        super().__init__("social", bus)

    async def handle_message(self, msg):

        if msg["type"] != "tool_request":
            return

        payload = msg["payload"]

        request_id = payload["original_msg_id"]
        step = payload.get("step", "")
        goal = payload.get("goal", "")
        history = payload.get("history") or []
        custom_instructions = str(payload.get("custom_instructions") or "").strip()
        preferred_address = str(payload.get("preferred_address") or "").strip()
        chat_system_prompt = str(payload.get("chat_system_prompt") or "").strip()

        self.publish_runtime_event("item.started", msg, {"item_type": "social"})

        try:

            # Safety first (psychologist-mode spec §2): crisis words get the
            # library's safety answer; no model is asked in this turn.
            try:
                from services.safety_guard import risk_level, safety_reply

                level = risk_level(goal)
            except Exception:  # noqa: BLE001
                level = ""
            if level:
                safe_text = safety_reply(level).text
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
                            "result": safe_text,
                        },
                    },
                )
                return

            messages = []
            for item in history[-12:]:
                role = "assistant" if item.get("role") in {"assistant", "agent"} else "user"
                content = str(item.get("content") or "").strip()
                if content:
                    messages.append({"role": role, "content": content})
            messages.append({"role": "user", "content": step or goal})

            prompt_parts = [
                "Ты Jarvis — живой персональный AI-ассистент пользователя.",
                "Отвечай естественно, по-человечески и прямо на последнюю реплику.",
                "Не описывай свою работу, не создавай варианты ответа, не добавляй мета-комментарии.",
                "Для простого приветствия отвечай коротко и тепло, без шаблонных анкет и лишних уточнений.",
                "Не исправляй и не переписывай собственный ответ после его формулировки.",
                # Animated Mail.Ru Agent koloboks + emoji (rendered by chat.html).
                "В неформальном разговоре можешь иногда добавить эмодзи или анимированный "
                "стикер-колобок, но не больше одного стикера на ответ и не в деловых, "
                "технических или грустных ответах. Стикер пишется точно так: [[mult:имя]]. "
                "Доступные имена: " + ", ".join(AGENT_MULT_HINTS) + ".",
            ]
            if preferred_address:
                prompt_parts.append(f"Обращайся к пользователю как: {preferred_address}.")
            if custom_instructions:
                prompt_parts.append(f"Пользовательские инструкции:\n{custom_instructions[:12000]}")
            if chat_system_prompt:
                prompt_parts.append(f"Дополнительные инструкции этого чата:\n{chat_system_prompt[:12000]}")
            # Voice 2.0 stage 2: shared memory of this conversation (facts the
            # user stated, summary of its older part), same for every model.
            try:
                from services.conversation_context import CONTEXT

                CONTEXT.observe_user(goal)
                memory_block = CONTEXT.prompt_block(str(payload.get("chat_id") or ""))
                if memory_block:
                    prompt_parts.append(memory_block)
            except Exception:  # noqa: BLE001 - memory must never break a reply
                pass

            response_parts = []
            system_prompt = "\n".join(prompt_parts)
            cancelled = False
            # aclosing(): leaving the loop closes the provider stream at once
            # instead of whenever the generator happens to be collected.
            async with aclosing(llm_service.chat_stream(messages, system_prompt=system_prompt)) as stream:
                async for delta in stream:
                    if runtime_registry.is_request_cancelled(request_id):
                        cancelled = True
                        break
                    response_parts.append(delta)
                    self.publish_runtime_event(
                        "message.delta",
                        msg,
                        {
                            "message_id": request_id,
                            "content": delta,
                            "accumulated": "".join(response_parts),
                        },
                    )
            if cancelled:
                raise RuntimeError("ход отменён")
            response = "".join(response_parts).strip()

            if not response:
                # An empty/aborted stream is a failure, not an answer.
                raise RuntimeError("модель вернула пустой ответ")

            self.publish_runtime_event("item.completed", msg, {"item_type": "social"})

        except Exception as e:

            error_text = str(e).strip() or type(e).__name__
            logger.warning(
                "social_turn_failed",
                extra={"error_type": type(e).__name__, "request_id": request_id},
            )
            self.publish_runtime_event(
                "item.failed",
                msg,
                {"item_type": "social", "error": error_text},
            )
            # Report a real failure.  Previously "Ошибка SocialAgent: ..."
            # was sent as a normal tool result, then saved as the assistant
            # answer and the turn was reported as completed.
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
                        "error": f"Не удалось получить ответ модели: {error_text[:300]}",
                    },
                },
            )
            return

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
                    "result": response
                },
            },
        )
