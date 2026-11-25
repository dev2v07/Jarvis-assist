from __future__ import annotations

import unittest
from pathlib import Path


class LauncherContractTests(unittest.TestCase):
    """Guard the safe single-interpreter launcher contract."""

    SOURCE = (
        Path(__file__).resolve().parents[2] / "frontend" / "launch_jarvis.py"
    ).read_text(encoding="utf-8")

    def test_backend_child_uses_current_python_interpreter(self) -> None:
        # Same environment as the launcher; pythonw is swapped for its
        # python.exe sibling (no console streams kill the backend).
        self.assertIn("backend_command = [_console_python(sys.executable)", self.SOURCE)
        self.assertIn('path.with_name("python.exe")', self.SOURCE)
        self.assertIn('env["PYTHONPATH"]', self.SOURCE)

    def test_api_endpoint_is_explicitly_configurable(self) -> None:
        self.assertIn('"JARVIS_API_BASE_URL"', self.SOURCE)
        self.assertIn('"JARVIS_API_PORT"', self.SOURCE)

    def test_desktop_client_is_pinned_to_the_launcher_backend_port(self) -> None:
        self.assertIn('os.environ["JARVIS_API_BASE_URL"] = API_BASE_URL', self.SOURCE)
        api_source = (
            Path(__file__).resolve().parents[2] / "frontend" / "app" / "api.py"
        ).read_text(encoding="utf-8")
        self.assertIn("JARVIS_API_PORT", api_source)

    def test_incompatible_listener_is_not_force_killed(self) -> None:
        # Owner decision 2026-11-25: an orphaned *Jarvis* backend is replaced
        # on a new launch; any other program on the port is never touched.
        self.assertNotIn("taskkill", self.SOURCE.lower())
        self.assertIn("if not _is_jarvis_backend_process(pid):", self.SOURCE)
        self.assertIn("Порт API Jarvis занят другой программой", self.SOURCE)


if __name__ == "__main__":
    unittest.main()
