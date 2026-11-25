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


if __name__ == "__main__":
    unittest.main()
