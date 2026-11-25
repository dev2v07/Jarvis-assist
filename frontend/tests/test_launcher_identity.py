"""The launcher must not adopt a foreign backend on its port (A24-004)."""

from __future__ import annotations

import importlib
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


class _Response:
    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return self._payload


class LauncherIdentityTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        saved_hook = sys.excepthook
        saved_env = os.environ.get("JARVIS_API_BASE_URL")
        try:
            cls.launcher = importlib.import_module("launch_jarvis")
        finally:
            sys.excepthook = saved_hook
            if saved_env is None:
                os.environ.pop("JARVIS_API_BASE_URL", None)
            else:
                os.environ["JARVIS_API_BASE_URL"] = saved_env

    def _identity(self, **overrides):
        identity = {
            "service": "jarvis-backend",
            "frozen": False,
            "backend_root": str(self.launcher.BACKEND),
            "data_home": str(self.launcher.BACKEND / "data"),
        }
        identity.update(overrides)
        return {"cpu": 1, "backend": identity}

    def _matches(self, payload, env=None):
        env = dict(env or {})
        with patch.dict(os.environ, env), patch.object(
            self.launcher.requests, "get", return_value=_Response(payload)
        ):
            if "JARVIS_DATA_HOME" not in env:
                os.environ.pop("JARVIS_DATA_HOME", None)
            return self.launcher.backend_identity_matches()

    def test_own_checkout_and_data_home_is_reused(self):
        self.assertTrue(self._matches(self._identity()))

    def test_backend_from_another_checkout_is_rejected(self):
        self.assertFalse(self._matches(self._identity(backend_root=r"C:\other\Jarvis\backend")))

    def test_backend_with_other_data_home_is_rejected(self):
        self.assertFalse(self._matches(self._identity(data_home=r"C:\elsewhere\data")))

    def test_explicit_test_data_home_must_match(self):
        test_home = str(Path(self.launcher.BACKEND).parent / "_probe_data_home")
        payload = self._identity(data_home=test_home)
        self.assertTrue(self._matches(payload, {"JARVIS_DATA_HOME": test_home}))
        self.assertFalse(self._matches(self._identity(), {"JARVIS_DATA_HOME": test_home}))

    def test_old_backend_without_identity_is_rejected(self):
        self.assertFalse(self._matches({"cpu": 1, "ollama": True}))

    def test_frozen_mismatch_is_rejected(self):
        self.assertFalse(self._matches(self._identity(frozen=True)))


class LauncherStartupWaitTest(LauncherIdentityTest):
    """Cold backend start took 31 s; the launcher must not give up at 25 s."""

    def test_default_start_timeout_covers_measured_cold_start(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("JARVIS_BACKEND_START_TIMEOUT", None)
            self.assertGreaterEqual(self.launcher.backend_start_timeout(), 60)

    def test_wait_stops_early_when_backend_process_died(self):
        class _Dead:
            def poll(self):
                return 1

        import time as _time
        started = _time.monotonic()
        with patch.object(self.launcher.requests, "get", side_effect=self.launcher.requests.RequestException):
            self.assertFalse(self.launcher.wait_for_backend(timeout=30, process=_Dead()))
        self.assertLess(_time.monotonic() - started, 2)

    def _fake_process(self, name, cmdline):
        class _Proc:
            def __init__(self, pid):
                self.pid = pid

            def name(self):
                return name

            def cmdline(self):
                return cmdline

            def parents(self):
                return []

        return _Proc

    def test_only_jarvis_backend_processes_are_recognized(self):
        import psutil

        cases = [
            ("python.exe", ["python.exe", r"C:\projects\Jarvis\backend\main.py"], True),
            ("JarvisBackend.exe", [r"C:\Program Files\Jarvis\backend_runtime\JarvisBackend.exe"], True),
            ("python.exe", ["python.exe", r"C:\other\server.py"], False),
            ("nginx.exe", ["nginx.exe"], False),
        ]
        for name, cmdline, expected in cases:
            with patch.object(psutil, "Process", self._fake_process(name, cmdline)):
                self.assertEqual(self.launcher._is_jarvis_backend_process(123), expected, cmdline)

    def test_foreign_port_owner_is_never_stopped(self):
        import psutil

        terminated = []
        proc_cls = self._fake_process("nginx.exe", ["nginx.exe"])
        proc_cls.terminate = lambda self: terminated.append(self.pid)
        with patch.object(psutil, "Process", proc_cls):
            self.assertFalse(self.launcher.stop_stale_backend(4321, timeout=0.1))
        self.assertEqual(terminated, [])

    def test_backend_never_runs_under_pythonw(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            pythonw = Path(tmp) / "pythonw.exe"
            python = Path(tmp) / "python.exe"
            pythonw.write_bytes(b"")
            python.write_bytes(b"")
            self.assertEqual(self.launcher._console_python(str(pythonw)), str(python))
            self.assertEqual(self.launcher._console_python(str(python)), str(python))

    def test_stale_jarvis_backend_is_stopped(self):
        import psutil

        terminated = []
        proc_cls = self._fake_process("python.exe", ["python.exe", r"C:\projects\Jarvis\backend\main.py"])
        proc_cls.terminate = lambda self: terminated.append(self.pid)
        with patch.object(psutil, "Process", proc_cls), \
                patch.object(psutil, "wait_procs", return_value=([], [])), \
                patch.object(self.launcher, "default_port_listener", return_value=None):
            self.assertTrue(self.launcher.stop_stale_backend(4321, timeout=0.5))
        self.assertEqual(terminated, [4321])


if __name__ == "__main__":
    unittest.main()
