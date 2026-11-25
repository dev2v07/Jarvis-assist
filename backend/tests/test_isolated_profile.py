"""An explicit data/config profile must be fully isolated.

Runs ``import config`` in a child interpreter so module-level path resolution
and the legacy-config migration are exercised exactly as at backend start.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]

PROBE = r"""
import json, config
print(json.dumps({
    "upload": str(config.UPLOAD_DIR), "logs": str(config.LOG_DIR),
    "workspace": str(config.WORKSPACE_DIR), "backups": str(config.BACKUP_ROOT),
    "state": str(config.STATE_DB_PATH), "config_home": str(config.CONFIG_HOME),
}))
"""


class IsolatedProfileTest(unittest.TestCase):

    def test_override_keeps_all_mutable_paths_inside_the_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "data"
            conf = Path(tmp) / "config"
            env = dict(os.environ)
            env.update({
                "JARVIS_DATA_HOME": str(data),
                "JARVIS_CONFIG_HOME": str(conf),
                "PYTHONPATH": str(BACKEND),
                # Child prints Russian warnings; decode them as UTF-8.
                "PYTHONIOENCODING": "utf-8",
            })
            env.pop("JARVIS_STATE_DB_PATH", None)
            output = subprocess.run(
                [sys.executable, "-c", PROBE], cwd=str(BACKEND), env=env,
                capture_output=True, text=True, encoding="utf-8", timeout=60,
            )
            self.assertEqual(output.returncode, 0, output.stderr[-2000:])
            paths = json.loads(output.stdout.strip().splitlines()[-1])
            for key in ("upload", "logs", "workspace", "backups", "state"):
                self.assertTrue(
                    Path(paths[key]).resolve().is_relative_to(data.resolve()),
                    f"{key} escaped the profile: {paths[key]}",
                )
            # The developer's real provider keys are not copied in.
            self.assertFalse((conf / ".env").exists())


if __name__ == "__main__":
    unittest.main()
