"""Plugin folder loader and Figma MCP client against a fake MCP server."""

from __future__ import annotations

import base64
import json
import tempfile
import textwrap
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

from services.figma_mcp_service import FigmaMcpClient, FigmaService
from services.plugin_service import PluginService

PROJECT_PLUGINS = Path(__file__).resolve().parents[2] / "plugins"


class PluginServiceTest(unittest.TestCase):
    def make(self, tmp, files):
        root = Path(tmp)
        (root / "plugins").mkdir()
        for name, body in files.items():
            (root / "plugins" / name).write_text(textwrap.dedent(body), encoding="utf-8")
        return PluginService(root / "plugins", root / "state.json")

    def test_bundled_example_plugin_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = PluginService(PROJECT_PLUGINS, Path(tmp) / "state.json")
            self.assertIn(service.handle("Джарвис, подбрось монетку").text, {"Орёл, сэр.", "Решка, сэр."})
            self.assertEqual(service.handle("случайное число от 5 до 5").text, "Случайное число: 5.")
            self.assertIsNone(service.handle("расскажи как подбросить монетку красиво"))

    def test_toggle_persists_and_disables(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = self.make(tmp, {"hello.py": """
                PLUGIN = {"name": "Hi", "commands": [{"patterns": ["скажи привет"], "handler": lambda t, m: "Привет!"}]}
            """})
            self.assertEqual(service.handle("скажи привет").text, "Привет!")
            service.set_enabled("hello", False)
            self.assertIsNone(service.handle("скажи привет"))
            again = PluginService(service.plugins_dir, service.state_path)
            self.assertFalse(again.list_plugins()[0]["enabled"])

    def test_broken_plugin_is_reported_not_fatal(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = self.make(tmp, {"bad.py": "raise RuntimeError('x')\n", "_skip.py": "x = 1\n"})
            plugins = service.list_plugins()
            self.assertEqual([p["id"] for p in plugins], ["bad"])
            self.assertIn("RuntimeError", plugins[0]["error"])
            self.assertIsNone(service.handle("что угодно"))

    def test_handler_error_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = self.make(tmp, {"boom.py": """
                def h(t, m):
                    raise ValueError("no")
                PLUGIN = {"name": "Boom", "commands": [{"patterns": ["взорви"], "handler": h}]}
            """})
            reply = service.handle("взорви")
            self.assertFalse(reply.ok)
            self.assertIn("ошибкой", reply.text)


PNG = base64.b64encode(b"\x89PNG\r\n\x1a\nfake").decode()


class _FakeMcp(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if "id" not in body:
            self.send_response(202)
            self.end_headers()
            return
        method = body["method"]
        if method == "initialize":
            result = {"serverInfo": {"name": "Figma Dev Mode MCP"}, "capabilities": {}}
        elif method == "tools/list":
            result = {"tools": [{"name": "get_metadata"}, {"name": "get_screenshot"}]}
        elif body["params"]["name"] == "get_metadata":
            result = {"content": [{"type": "text", "text": '<frame name="Главный экран"><text name="Кнопка"/></frame>'}]}
        else:
            result = {"content": [{"type": "image", "data": PNG, "mimeType": "image/png"}]}
        payload = json.dumps({"jsonrpc": "2.0", "id": body["id"], "result": result})
        data = f"event: message\ndata: {payload}\n\n".encode()  # SSE framing
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Mcp-Session-Id", "s-1")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class FigmaMcpTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), _FakeMcp)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}/mcp"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_status_selection_and_screenshot(self):
        service = FigmaService(lambda: FigmaMcpClient(self.url))
        self.assertIn("get_screenshot", service.status_text())
        self.assertEqual(service.selection_text(), "В Figma выделено: Главный экран, Кнопка.")
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch("services.app_command_service.AppCommandService.reveal_in_explorer"):
                text, path = FigmaService(
                    lambda: FigmaMcpClient(self.url), screenshot_dir=Path(tmp)
                ).screenshot()
            self.assertTrue(text.startswith("Выполнено, сэр."))
            self.assertTrue(Path(path).read_bytes().startswith(b"\x89PNG"))

    def test_unreachable_server_gives_setup_hint(self):
        service = FigmaService(lambda: FigmaMcpClient("http://127.0.0.1:9/mcp", timeout=1))
        status = service.status()
        self.assertFalse(status.connected)
        self.assertIn("Dev Mode MCP", status.error)

    def test_phrase_parser(self):
        self.assertEqual(FigmaService.parse("Джарвис, фигма статус"), "status")
        self.assertEqual(FigmaService.parse("что выделено в фигме"), "selection")
        self.assertEqual(FigmaService.parse("сделай скриншот из фигмы"), "screenshot")
        self.assertIsNone(FigmaService.parse("сделай скриншот"))
        self.assertIsNone(FigmaService.parse("расскажи про фигуры"))


if __name__ == "__main__":
    unittest.main()
