from __future__ import annotations

import asyncio
import uuid
import time
import os
from datetime import datetime, timezone
from pathlib import Path

from core.agent_base import Agent
from config import (
    BACKUP_ROOT,
    CHROMA_PATH,
    CONFIG_HOME,
    FACTS_PATH,
    UPLOAD_DIR,
    BACKUP_SCHEDULE_HOURS
    ,STATE_DB_PATH
)

from utils.tooling import backup_data, list_backups, newest_backup_time


class BackupAgent(Agent):

    def __init__(self, bus):
        super().__init__("backup", bus)

        self.backup_root = str(BACKUP_ROOT)

        self.sources = [
            str(CHROMA_PATH),
            str(FACTS_PATH),
            str(UPLOAD_DIR),
            str(STATE_DB_PATH),
            # The owner requires settings/secrets in the explicit backup.
            # Keep this source last; backup_data skips missing paths.
            str(CONFIG_HOME),
        ]

        self._scheduler_task = None
        self._last_backup: str | None = None
        self._last_error: str | None = None
        self._next_backup_at: str | None = None

    # --------------------------------
    # запуск агента
    # --------------------------------

    @staticmethod
    def auto_backup_enabled() -> bool:
        """Owner decision 24.11: backups are manual only.

        The scheduler stays available for an explicit opt-in
        (JARVIS_AUTO_BACKUP=1) but never starts by default.
        """
        return str(os.getenv("JARVIS_AUTO_BACKUP", "") or "").strip().lower() in {"1", "true", "yes", "on"}

    async def on_start(self):

        if not self.auto_backup_enabled():
            return

        if not self._scheduler_task:

            self._scheduler_task = asyncio.create_task(
                self._scheduler()
            )

    async def on_stop(self):
        if self._scheduler_task:
            self._scheduler_task.cancel()
            try:
                await self._scheduler_task
            except asyncio.CancelledError:
                pass
            self._scheduler_task = None

    # --------------------------------
    # планировщик backup
    # --------------------------------

    async def _scheduler(self):

        while True:

            try:

                delay = self._seconds_until_due()
                self._next_backup_at = datetime.now(timezone.utc).timestamp() + delay
                await asyncio.sleep(delay)
                path = await asyncio.to_thread(backup_data, self.sources, self.backup_root, True)
                self._last_backup = path
                self._last_error = None
                self.publish_runtime_event("backup.completed", {"payload": {}}, {"path": path})
                print(f"[BackupAgent] Backup created: {path}")

            except Exception as e:
                if isinstance(e, asyncio.CancelledError):
                    raise
                self._last_error = str(e)
                print(f"[BackupAgent ERROR] {e}")

    STARTUP_GRACE_SECONDS = 120

    def _seconds_until_due(self) -> float:
        """Schedule from the newest existing backup, not from process start.

        The old timer restarted at every backend launch, so with sessions
        shorter than the interval an automatic backup never ran (A24-013).
        An overdue backup runs shortly after startup instead.
        """
        interval = BACKUP_SCHEDULE_HOURS * 3600
        newest = newest_backup_time(self.backup_root)
        if newest is None:
            return float(self.STARTUP_GRACE_SECONDS)
        remaining = newest + interval - time.time()
        return float(max(self.STARTUP_GRACE_SECONDS, remaining))

    def status(self) -> dict:
        last_backup = self._last_backup
        if not last_backup:
            newest = sorted(Path(self.backup_root).glob("*.zip")) if Path(self.backup_root).is_dir() else []
            last_backup = str(newest[-1]) if newest else None
        return {
            "mode": "auto" if self.auto_backup_enabled() else "manual",
            "enabled": bool(self._scheduler_task and not self._scheduler_task.done()),
            "interval_hours": BACKUP_SCHEDULE_HOURS,
            "sources": self.sources,
            "last_backup": last_backup,
            "last_error": self._last_error,
            "next_backup_at": self._next_backup_at,
        }

    # --------------------------------
    # обработка сообщений
    # --------------------------------

    async def handle_message(self, msg):

        msg_type = msg.get("type")

        payload = msg.get("payload", {})

        request_id = payload.get("original_msg_id")

        try:

            # -------------------------
            # создать backup
            # -------------------------

            if msg_type == "tool_request":

                path = backup_data(
                    self.sources,
                    self.backup_root,
                    True,
                )

                result = f"Backup создан:\n{path}"

            # -------------------------
            # список backup
            # -------------------------

            elif msg_type == "list_backups":

                backups = list_backups(
                    self.backup_root
                )

                if backups:

                    result = "Резервные копии:\n" + "\n".join(backups)

                else:

                    result = "Резервные копии отсутствуют"

            else:
                return

        except Exception as e:

            result = f"BackupAgent error: {str(e)}"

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
                },
            },
        )
