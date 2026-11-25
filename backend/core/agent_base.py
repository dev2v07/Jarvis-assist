from __future__ import annotations
import asyncio
from typing import Any, Dict
from core.message_bus import MessageBus


class ChatTurnFailed(RuntimeError):
    """A chat turn ended with an explicit failure instead of an answer.

    The message is user-safe (no keys, endpoints or tracebacks).  The chat
    route turns it into an HTTP error and a ``turn.failed`` event; it is not
    stored as an assistant answer.
    """


class Agent:

    def __init__(self, name: str, bus: MessageBus):

        self.name = name
        self.bus = bus

        self.bus.register_agent(name)

        self._task: asyncio.Task | None = None
        self._lifecycle_task: asyncio.Task | None = None
        self._running = False


    # ---------------------------
    # start agent
    # ---------------------------

    def start(self):

        if not self._task:
            self._running = True
            on_start = getattr(self, "on_start", None)
            if on_start:
                self._lifecycle_task = asyncio.create_task(on_start())
            self._task = asyncio.create_task(self.run())


    # ---------------------------
    # stop agent
    # ---------------------------

    async def stop(self):

        self._running = False

        if self._task:
            self._task.cancel()

            try:
                await self._task
            except asyncio.CancelledError:
                pass
            finally:
                self._task = None

        if self._lifecycle_task:
            self._lifecycle_task.cancel()
            try:
                await self._lifecycle_task
            except asyncio.CancelledError:
                pass
            finally:
                self._lifecycle_task = None

        on_stop = getattr(self, "on_stop", None)
        if on_stop:
            await on_stop()


    # ---------------------------
    # main loop
    # ---------------------------

    async def run(self):

        while self._running:

            message = None

            try:

                message = await self.bus.receive(self.name)

                await self.handle_message(message)

            except asyncio.CancelledError:

                raise

            except Exception as e:

                print(f"[{self.name}] error:", e)
                await self._report_request_failure(message, e)

    async def _report_request_failure(self, message, error: BaseException) -> None:
        """Give the waiting chat turn a terminal outcome instead of hanging.

        Before this, an exception in any agent only reached stdout; the
        ``MainAgent.pending`` future was never resolved and ``POST /chat``
        waited forever (A24-006).
        """
        if self.name == "main" or not isinstance(message, dict):
            return
        payload = message.get("payload") or {}
        if not isinstance(payload, dict):
            return
        request_id = payload.get("original_msg_id") or payload.get("id")
        if not request_id:
            return
        try:
            await self.bus.send(
                "main",
                {
                    "id": f"{self.name}-failure-{request_id}",
                    "from": self.name,
                    "to": "main",
                    "type": "request_failed",
                    "payload": {
                        "original_msg_id": request_id,
                        "error": f"внутренняя ошибка агента {self.name} ({type(error).__name__})",
                    },
                },
            )
        except Exception as report_error:  # pragma: no cover - bus is in-memory
            print(f"[{self.name}] failure report error:", report_error)


    # ---------------------------
    # message handler
    # ---------------------------

    async def handle_message(self, msg: Dict[str, Any]):

        raise NotImplementedError

    def publish_runtime_event(self, event_type: str, msg: Dict[str, Any], payload: Dict[str, Any] | None = None):
        """Publish a Codex-like lifecycle event without changing bus contracts."""
        from services.runtime_service import runtime_registry

        source_payload = msg.get("payload", {}) or {}
        runtime_registry.publish_event(
            event_type=event_type,
            source=self.name,
            request_id=source_payload.get("original_msg_id") or source_payload.get("id"),
            payload={
                "chat_id": source_payload.get("chat_id"),
                "turn_id": source_payload.get("turn_id"),
                "agent": self.name,
                **dict(payload or {}),
            },
        )
