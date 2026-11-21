"""Local app-server JSON-RPC/WebSocket router."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect


def create_app_server_router(*, app_server, runtime_registry):
    router = APIRouter()

    @router.post("/app-server/rpc")
    async def app_server_rpc(request: dict):
        """JSON-RPC 2.0 transport for local Codex-like app-server clients."""
        return await app_server.handle(request)

    @router.websocket("/app-server/ws")
    async def app_server_websocket(websocket: WebSocket):
        """Bidirectional local transport with lifecycle event notifications."""
        await websocket.accept()
        cursor = 0
        try:
            while True:
                try:
                    request = await asyncio.wait_for(websocket.receive_json(), timeout=0.25)
                    response = await app_server.handle(request)
                    if response is not None:
                        await websocket.send_json(response)
                except asyncio.TimeoutError:
                    pass

                events = runtime_registry.list_events(limit=256)
                for event in events[cursor:]:
                    await websocket.send_json({
                        "jsonrpc": "2.0",
                        "method": "event",
                        "params": event,
                    })
                cursor = len(events)
        except WebSocketDisconnect:
            return

    return router
