"""Single-owner coordination for Jarvis voice sessions and voice turns.

This is deliberately an in-memory lifecycle guard, not a second history or
session database. Voice turns continue to be persisted by ChatStore.

Voice Mode 2.0 (Phase B): the manager is also the single owner of the
per-turn state.  Every turn has an identity, a status and a cancellation
token.  Workers (microphone, turn worker, conversation worker, TTS) never keep
their own copy of "the current turn": they ask the manager whether the turn
they hold is still current and not cancelled before persisting or speaking.
"""

from __future__ import annotations

import threading
import time
import uuid
from collections import deque
from typing import Any


TURN_STATUSES = (
    "listening",
    "transcribing",
    "processing",
    "executing_tool",
    "generating",
    "speaking",
    "interrupted",
    "completed",
    "cancelled",
    "failed",
)
TERMINAL_TURN_STATUSES = frozenset({"interrupted", "completed", "cancelled", "failed"})


class VoiceSessionManager:
    """Allow exactly one active voice owner at a time."""

    RECENT_TURNS = 20

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._active: dict[str, Any] | None = None
        self._turns: dict[str, dict[str, Any]] = {}
        self._tokens: dict[str, threading.Event] = {}
        self._recent: deque[str] = deque(maxlen=self.RECENT_TURNS)
        self._current_turn_id = ""

    # ------------------------------------------------------------------
    # Session lifecycle (unchanged public contract)
    # ------------------------------------------------------------------
    def start(self, *, source: str, chat_id: str, replace: bool = False) -> dict[str, Any]:
        source = str(source or "widget").strip().lower()
        if source not in {"widget", "chat"}:
            raise ValueError("source must be widget or chat")
        chat_id = str(chat_id or "default")
        with self._lock:
            if self._active and not replace:
                raise RuntimeError("voice session already active")
            session = {
                "session_id": "voice_" + uuid.uuid4().hex,
                "source": source,
                "chat_id": chat_id,
                "state": "starting",
                "active": True,
                "started_at": time.time(),
                "current_turn_id": "",
                "generation_id": "",
                "input_state": "idle",
                "output_state": "idle",
            }
            self._active = session
            return dict(session)

    def stop(self, *, session_id: str | None = None, source: str | None = None) -> dict[str, Any] | None:
        with self._lock:
            if not self._active:
                return None
            if session_id and session_id != self._active["session_id"]:
                return None
            if source and source != self._active["source"]:
                return None
            ended = dict(self._active)
            ended["state"] = "stopped"
            ended["active"] = False
            # A closed session cannot keep a running turn: every worker that
            # still holds it will see the token and drop its late result.
            for turn_id, turn in self._turns.items():
                if turn.get("session_id") == ended["session_id"] and turn.get("status") not in TERMINAL_TURN_STATUSES:
                    token = self._tokens.get(turn_id)
                    if token is not None:
                        token.set()
                    turn["cancel_reason"] = turn.get("cancel_reason") or "session_closed"
            self._active = None
            return ended

    def update(self, **values: Any) -> dict[str, Any] | None:
        with self._lock:
            if not self._active:
                return None
            self._active.update(values)
            return dict(self._active)

    def status(self) -> dict[str, Any]:
        with self._lock:
            result = dict(self._active or {"active": False})
            current = self._turns.get(self._current_turn_id)
            result["current_turn"] = self._public_turn(current) if current else None
            return result

    @property
    def active(self) -> dict[str, Any] | None:
        with self._lock:
            return dict(self._active) if self._active else None

    # ------------------------------------------------------------------
    # Turn lifecycle
    # ------------------------------------------------------------------
    @staticmethod
    def _public_turn(turn: dict[str, Any] | None) -> dict[str, Any] | None:
        if turn is None:
            return None
        return {key: value for key, value in turn.items() if not key.startswith("_")}

    def begin_turn(
        self,
        *,
        turn_id: str | None = None,
        chat_id: str = "",
        session_id: str = "",
        status: str = "processing",
    ) -> tuple[dict[str, Any], dict[str, Any] | None]:
        """Create the new current turn.

        Returns ``(turn, previous)`` where ``previous`` is the former current
        turn if it had not reached a terminal status yet.  The caller decides
        how to end it (supersede, interrupt); the manager never plays audio.
        """
        turn_id = str(turn_id or uuid.uuid4().hex[:12])
        if status not in TURN_STATUSES:
            raise ValueError(f"unknown turn status: {status}")
        with self._lock:
            previous = self._turns.get(self._current_turn_id)
            if previous is not None and previous.get("status") in TERMINAL_TURN_STATUSES:
                previous = None
            existing = self._turns.get(turn_id)
            if existing is not None:
                # A repeated callback for the same turn is not a new turn.
                self._current_turn_id = turn_id
                return dict(existing), None
            if not session_id and self._active:
                session_id = str(self._active.get("session_id") or "")
            if not chat_id and self._active:
                chat_id = str(self._active.get("chat_id") or "")
            turn = {
                "turn_id": turn_id,
                "session_id": str(session_id or ""),
                "chat_id": str(chat_id or ""),
                "user_message_id": "",
                "assistant_message_id": "",
                "generation_id": "",
                "started_at": time.time(),
                "completed_at": None,
                "status": status,
                "cancel_reason": "",
                "error": "",
            }
            self._turns[turn_id] = turn
            self._tokens[turn_id] = threading.Event()
            self._recent.append(turn_id)
            self._current_turn_id = turn_id
            self._trim()
            if self._active and (not session_id or self._active.get("session_id") == session_id):
                self._active["current_turn_id"] = turn_id
                self._active["generation_id"] = ""
            return dict(turn), (dict(previous) if previous else None)

    def _trim(self) -> None:
        keep = set(self._recent) | {self._current_turn_id}
        for turn_id in list(self._turns):
            if turn_id not in keep and self._turns[turn_id].get("status") in TERMINAL_TURN_STATUSES:
                self._turns.pop(turn_id, None)
                self._tokens.pop(turn_id, None)

    def get_turn(self, turn_id: str) -> dict[str, Any] | None:
        with self._lock:
            turn = self._turns.get(str(turn_id or ""))
            return dict(turn) if turn else None

    def cancel_token(self, turn_id: str) -> threading.Event | None:
        with self._lock:
            return self._tokens.get(str(turn_id or ""))

    def is_cancelled(self, turn_id: str) -> bool:
        token = self.cancel_token(turn_id)
        return bool(token is not None and token.is_set())

    def is_turn_current(self, turn_id: str) -> bool:
        """True while ``turn_id`` is the newest turn and was not cancelled."""
        with self._lock:
            turn_id = str(turn_id or "")
            if not turn_id or turn_id != self._current_turn_id:
                return False
            token = self._tokens.get(turn_id)
            if token is not None and token.is_set():
                return False
            turn = self._turns.get(turn_id)
            return bool(turn and turn.get("status") not in TERMINAL_TURN_STATUSES)

    def set_turn_status(self, turn_id: str, status: str, **fields: Any) -> bool:
        """Move a live turn to a non-terminal status; stale turns are refused."""
        if status not in TURN_STATUSES or status in TERMINAL_TURN_STATUSES:
            raise ValueError(f"not a live turn status: {status}")
        with self._lock:
            turn = self._turns.get(str(turn_id or ""))
            token = self._tokens.get(str(turn_id or ""))
            if turn is None or turn.get("status") in TERMINAL_TURN_STATUSES:
                return False
            if token is not None and token.is_set():
                return False
            turn["status"] = status
            turn.update(fields)
            if status == "generating" and fields.get("generation_id") and self._active:
                if self._active.get("current_turn_id") == turn["turn_id"]:
                    self._active["generation_id"] = fields["generation_id"]
            return True

    def set_turn_fields(self, turn_id: str, **fields: Any) -> bool:
        """Attach identities (message ids, generation id) without changing status."""
        with self._lock:
            turn = self._turns.get(str(turn_id or ""))
            if turn is None:
                return False
            turn.update(fields)
            return True

    def cancel_turn(self, turn_id: str, reason: str) -> dict[str, Any] | None:
        """Signal cancellation; the terminal status is set by ``finish_turn``."""
        with self._lock:
            turn = self._turns.get(str(turn_id or ""))
            if turn is None:
                return None
            token = self._tokens.get(turn["turn_id"])
            if token is not None:
                token.set()
            if not turn.get("cancel_reason"):
                turn["cancel_reason"] = str(reason or "cancelled")
            return dict(turn)

    def finish_turn(self, turn_id: str, status: str, *, reason: str = "", error: str = "") -> bool:
        """Set the terminal status once.  Returns False when already terminal."""
        if status not in TERMINAL_TURN_STATUSES:
            raise ValueError(f"not a terminal turn status: {status}")
        with self._lock:
            turn = self._turns.get(str(turn_id or ""))
            if turn is None or turn.get("status") in TERMINAL_TURN_STATUSES:
                return False
            turn["status"] = status
            turn["completed_at"] = time.time()
            if reason and not turn.get("cancel_reason"):
                turn["cancel_reason"] = reason
            if error:
                turn["error"] = str(error)[:200]
            if status in {"cancelled", "interrupted"}:
                token = self._tokens.get(turn["turn_id"])
                if token is not None:
                    token.set()
            if self._active and self._active.get("current_turn_id") == turn["turn_id"]:
                self._active["generation_id"] = ""
            return True

    def live_turns(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                dict(turn) for turn in self._turns.values()
                if turn.get("status") not in TERMINAL_TURN_STATUSES
            ]

    def recent_turns(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                self._public_turn(self._turns[turn_id])
                for turn_id in self._recent if turn_id in self._turns
            ]
