from __future__ import annotations

import logging
import uuid

from core.agent_base import Agent
from services.sysadmin_service import SYSADMIN

logger = logging.getLogger("jarvis.performance")


class PerformanceAgent(Agent):
    """SYSADMIN entry point for monitoring and bounded Windows actions."""

    def __init__(self, bus):
        super().__init__("performance", bus)

    async def handle_message(self, msg):

        if msg["type"] != "tool_request":
            return

        payload = msg["payload"]
        request_id = payload["original_msg_id"]
        step_meta = payload.get("step_meta") or {}
        action = step_meta.get("sysadmin_action")

        try:
            if action:
                outcome = SYSADMIN.execute(
                    action,
                    step_meta.get("sysadmin_params") or {},
                    chat_id=str(payload.get("chat_id") or "default"),
                )
                result = outcome.text
            else:
                result = SYSADMIN.system_report()
        except Exception:
            logger.exception("sysadmin operation failed")
            result = "Системная операция не выполнена. Проверьте права и повторите попытку."

        await self.bus.send(
            "executor",
            {
                "id": str(uuid.uuid4()),
                "from": self.name,
                "to": "executor",
                "type": "tool_result",
                "payload": {
                    "original_msg_id": request_id,
                    "result": result,
                },
            },
        )
