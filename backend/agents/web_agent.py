from __future__ import annotations

import uuid
import re
import asyncio

from core.agent_base import Agent


class WebAgent(Agent):

    def __init__(self, bus):
        super().__init__("web", bus)

    async def handle_message(self, msg):

        if msg["type"] != "tool_request":
            return

        payload = msg["payload"]

        request_id = payload["original_msg_id"]
        step = payload.get("step", "")
        target = payload.get("target")

        print(f"[WEB] step: {step}")

        try:

            result = await self.run_browser_task(step, target)

        except Exception as e:

            result = f"WebAgent error: {str(e)}"

        await self.bus.send(
            "executor",
            {
                "id": str(uuid.uuid4()),
                "from": self.name,
                "to": "executor",
                "type": "tool_result",
                "payload": {
                    "original_msg_id": request_id,
                    "result": result
                }
            }
        )

    async def run_browser_task(self, step: str, target: str | None):
        """Open sites and searches in the user's visible default browser.

        This used to drive a *headless* Chromium and then report "YouTube
        открыт" although nothing appeared on screen.  Browser commands are
        user-visible actions, so they go through the same verified
        AppCommandService as Voice Mode.
        """
        from services.app_command_service import APP_COMMANDS, AppCommand

        step_lower = step.lower()
        if target:
            command = AppCommand("open_site", target=target)
        elif "youtube" in step_lower or "ютуб" in step_lower:
            command = AppCommand("open_site", target="https://youtube.com")
        elif "найди" in step_lower:
            query = step_lower.replace("найди", "").strip()
            command = AppCommand("web_search", text=query) if query else AppCommand("open_site", target="https://google.com")
        else:
            command = AppCommand("open_site", target="https://google.com")
        result = await asyncio.to_thread(APP_COMMANDS.execute, command)
        return result.message
