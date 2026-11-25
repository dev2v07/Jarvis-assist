"""Figma connection over MCP (Model Context Protocol).

Jarvis is an MCP *client* of the Figma desktop app's local MCP server
(Figma → Preferences → «Enable Dev Mode MCP Server», default
``http://127.0.0.1:3845/mcp``).  The local server needs no token: it only
answers on this computer and works with the file/selection open in Figma.
The URL can be changed with ``FIGMA_MCP_URL``.

Only JSON-RPC over HTTP (MCP "streamable HTTP" transport) is used; responses
may be plain JSON or a short SSE stream, both are parsed.

Commands exposed to chat/voice:
* «фигма статус» / «подключи фигму»  -> connection status + tool list;
* «что выделено в фигме»             -> get_metadata for the current selection;
* «скриншот из фигмы»                -> get_screenshot of the selection, saved
                                        as PNG and revealed in Explorer.
"""

from __future__ import annotations

import base64
import itertools
import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import requests

DEFAULT_URL = "http://127.0.0.1:3845/mcp"
PROTOCOL_VERSION = "2025-06-18"


class FigmaMcpError(RuntimeError):
    pass


@dataclass
class FigmaStatus:
    connected: bool
    url: str
    server: str = ""
    tools: list[str] = field(default_factory=list)
    error: str = ""

    def as_dict(self) -> dict:
        return {
            "connected": self.connected, "url": self.url, "server": self.server,
            "tools": self.tools, "error": self.error,
        }


class FigmaMcpClient:
    def __init__(self, url: str | None = None, timeout: float = 8.0, session=None) -> None:
        self.url = url or os.environ.get("FIGMA_MCP_URL") or DEFAULT_URL
        self.timeout = timeout
        self.http = session or requests.Session()
        self._ids = itertools.count(1)
        self._session_id = ""
        self._initialized = False

    # -- transport -------------------------------------------------------------

    @staticmethod
    def _parse_body(response) -> dict:
        content_type = response.headers.get("Content-Type", "")
        text = response.text or ""
        if "text/event-stream" in content_type:
            last = None
            for line in text.splitlines():
                if line.startswith("data:"):
                    payload = line[5:].strip()
                    if payload:
                        try:
                            last = json.loads(payload)
                        except ValueError:
                            continue
                        if isinstance(last, dict) and ("result" in last or "error" in last):
                            return last
            if last is None:
                raise FigmaMcpError("пустой ответ MCP")
            return last
        try:
            return response.json() if text else {}
        except ValueError as error:
            raise FigmaMcpError("некорректный ответ MCP") from error

    def _post(self, payload: dict) -> dict:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": PROTOCOL_VERSION,
        }
        if self._session_id:
            headers["Mcp-Session-Id"] = self._session_id
        try:
            response = self.http.post(self.url, json=payload, headers=headers, timeout=self.timeout)
        except requests.RequestException as error:
            raise FigmaMcpError(
                "Figma MCP недоступен. Откройте Figma Desktop и включите "
                "Preferences → Enable Dev Mode MCP Server."
            ) from error
        session_id = response.headers.get("Mcp-Session-Id")
        if session_id:
            self._session_id = session_id
        if response.status_code >= 400:
            raise FigmaMcpError(f"Figma MCP ответил HTTP {response.status_code}")
        return self._parse_body(response) if "id" in payload else {}

    def _request(self, method: str, params: dict | None = None) -> dict:
        reply = self._post({"jsonrpc": "2.0", "id": next(self._ids), "method": method, "params": params or {}})
        if "error" in reply:
            message = str((reply.get("error") or {}).get("message") or "ошибка")
            raise FigmaMcpError(f"Figma MCP: {message[:200]}")
        return reply.get("result") or {}

    def initialize(self) -> dict:
        result = self._request("initialize", {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "Jarvis", "version": "1.0"},
        })
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self._initialized = True
        return result

    def _ensure(self):
        if not self._initialized:
            self.initialize()

    def list_tools(self) -> list[dict]:
        self._ensure()
        return list(self._request("tools/list").get("tools") or [])

    def call_tool(self, name: str, arguments: dict | None = None) -> list[dict]:
        self._ensure()
        result = self._request("tools/call", {"name": name, "arguments": arguments or {}})
        if result.get("isError"):
            texts = [c.get("text", "") for c in result.get("content") or [] if c.get("type") == "text"]
            raise FigmaMcpError(" ".join(texts)[:300] or f"инструмент {name} вернул ошибку")
        return list(result.get("content") or [])


class FigmaService:
    """High-level Figma commands for chat, voice and the composer menu."""

    def __init__(self, client_factory=None, screenshot_dir: Path | None = None) -> None:
        self._client_factory = client_factory or FigmaMcpClient
        self._screenshot_dir = screenshot_dir

    def status(self) -> FigmaStatus:
        client = self._client_factory()
        try:
            info = client.initialize()
            tools = [str(t.get("name")) for t in client.list_tools()]
            server = str((info.get("serverInfo") or {}).get("name") or "Figma")
            return FigmaStatus(True, client.url, server, tools)
        except FigmaMcpError as error:
            return FigmaStatus(False, client.url, error=str(error))

    def status_text(self) -> str:
        status = self.status()
        if not status.connected:
            return status.error
        tools = ", ".join(status.tools[:8]) or "нет инструментов"
        return f"Figma подключена через MCP ({status.server}). Доступно: {tools}."

    def selection_text(self) -> str:
        client = self._client_factory()
        try:
            content = client.call_tool("get_metadata")
        except FigmaMcpError as error:
            return str(error)
        texts = [c.get("text", "") for c in content if c.get("type") == "text"]
        text = "\n".join(t for t in texts if t).strip()
        if not text:
            return "В Figma ничего не выделено."
        names = re.findall(r'name="([^"]+)"', text)
        if names:
            unique = list(dict.fromkeys(names))
            return "В Figma выделено: " + ", ".join(unique[:12]) + ("…" if len(unique) > 12 else "") + "."
        return "В Figma выделено:\n" + text[:1200]

    def screenshot(self) -> tuple[str, str]:
        client = self._client_factory()
        try:
            content = client.call_tool("get_screenshot")
        except FigmaMcpError as error:
            return str(error), ""
        image = next((c for c in content if c.get("type") == "image" and c.get("data")), None)
        if image is None:
            return "Figma не вернула изображение. Выделите фрейм в Figma и повторите.", ""
        directory = self._screenshot_dir or (
            Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Pictures" / "Jarvis Screenshots"
        )
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"figma_{time.strftime('%Y%m%d_%H%M%S')}.png"
        path.write_bytes(base64.b64decode(image["data"]))
        try:
            from services.app_command_service import AppCommandService

            AppCommandService.reveal_in_explorer(path)
        except Exception:
            pass
        return "Выполнено, сэр. Макет из Figma сохранён: " + str(path), str(path)

    # -- phrase routing ----------------------------------------------------------

    @staticmethod
    def parse(text: str) -> str | None:
        g = " ".join(str(text or "").lower().replace("ё", "е").split()).strip(" .!?")
        g = re.sub(r"^(?:джарвис|jarvis)[,\s]+", "", g)
        if not re.search(r"\b(?:фигм\w*|figma)\b", g):
            return None
        if re.search(r"скрин|снимок|картинк|экспорт", g):
            return "screenshot"
        if re.search(r"выделен|выбран|что\s+(?:открыто|в)|структур", g):
            return "selection"
        if re.search(r"статус|подключ|провер|работает", g):
            return "status"
        return None

    def handle(self, text: str) -> str | None:
        action = self.parse(text)
        if action == "status":
            return self.status_text()
        if action == "selection":
            return self.selection_text()
        if action == "screenshot":
            return self.screenshot()[0]
        return None


FIGMA = FigmaService()
