from __future__ import annotations

import logging
import uuid

from core.agent_base import Agent
from services.llm_service import llm_service

logger = logging.getLogger("jarvis.game_coach")


class GameCoachAgent(Agent):
    """GAME 1.0 coach: game-aware advice, tactics and free dialogue."""

    MAX_HISTORY_MESSAGES = 10

    def __init__(self, bus):
        super().__init__("game_coach", bus)

    async def handle_message(self, msg):

        if msg["type"] != "tool_request":
            return

        payload = msg["payload"]

        step = str(payload.get("step") or "").strip()
        goal = str(payload.get("goal") or "").strip()
        question = step or goal
        custom_instructions = str(payload.get("custom_instructions") or "").strip()
        chat_system_prompt = str(payload.get("chat_system_prompt") or "").strip()

        messages = self._history_messages(payload.get("history"))
        if question:
            messages.append({"role": "user", "content": question[:6000]})
        if not messages:
            messages.append({
                "role": "user",
                "content": "Поздоровайся и предложи помощь как игровой тренер.",
            })

        try:
            response = await llm_service.chat(
                messages,
                system_prompt=self._system_prompt(custom_instructions, chat_system_prompt),
            )
            result = str(response or "").strip() or (
                "Игровой тренер не смог подготовить ответ. Уточните вопрос и попробуйте ещё раз."
            )
        except Exception:
            # The technical cause belongs to the local backend log; the user
            # sees a turn failure (not a stored pseudo-answer) free of
            # endpoints, keys and provider internals.
            logger.exception("game coach request failed")
            await self.bus.send(
                "executor",
                {
                    "id": str(uuid.uuid4()),
                    "from": self.name,
                    "to": "executor",
                    "type": "tool_failed",
                    "payload": {
                        "original_msg_id": payload["original_msg_id"],
                        "error": (
                            "Не удалось получить ответ игрового тренера. "
                            "Проверьте подключение и попробуйте ещё раз."
                        ),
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
                    "original_msg_id": payload["original_msg_id"],
                    "result": result,
                },
            },
        )

    def _history_messages(self, history) -> list[dict[str, str]]:
        messages: list[dict[str, str]] = []
        if not isinstance(history, list):
            return messages
        for item in history[-self.MAX_HISTORY_MESSAGES:]:
            if not isinstance(item, dict):
                continue
            content = str(item.get("content") or "").strip()
            if not content:
                continue
            role = "assistant" if str(item.get("role") or "") in {"assistant", "agent"} else "user"
            messages.append({"role": role, "content": content[:6000]})
        return messages

    @staticmethod
    def _system_prompt(custom_instructions: str, chat_system_prompt: str) -> str:
        parts = [
            "Ты JARVIS GAME COACH — игровой тренер внутри Jarvis.",
            "Помогай с советами, тактикой, прохождением, разбором игровых ситуаций и обычным диалогом об играх.",
            "Опирайся на активную игру из пользовательского контекста; если игра не названа — коротко уточни её.",
            "Не выдумывай факты о конкретных патчах, предметах или таймингах; если не уверен, честно скажи об этом.",
            "Не раскрывай внутренние адреса, ключи, конфигурацию провайдеров и технические детали.",
            "Отвечай по-русски, кратко и структурно: сначала суть, затем шаги или пункты.",
        ]
        if chat_system_prompt:
            parts.append("Пользовательские настройки стиля:\n" + chat_system_prompt[:2000])
        if custom_instructions:
            parts.append("Контекст текущего игрового запроса:\n" + custom_instructions[:2000])
        return "\n\n".join(parts)
