"""Voice runtime, dictation, status and model selection."""

from __future__ import annotations

import json
import os
import queue
import sys
import time
from pathlib import Path

import requests
from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *

from app.api import API_ROOT
from app.diagnostics import ui_trace as _ui_trace
from features.voice.dictation import VoiceDictationWorker
from features.voice.status_client import VoiceStatusClient


class VoiceMixin:
    """Voice behavior mixed into JarvisUI."""

    def _toggle_microphone_from_sidebar(self, checked):
        """Mute/unmute audio capture without stopping Jarvis itself."""
        self._microphone_enabled = bool(checked)
        if not self.jarvis_state:
            return

        def apply(data):
            if "microphone_enabled" in data:
                self._microphone_enabled = bool(data["microphone_enabled"])
            self._update_voice_debug(data)

        def failed(error):
            self.assistant_label.setText(f"Микрофон: ошибка переключения — {error}")

        self._run_network_operation(
            "voice-microphone",
            apply,
            failed,
            payload={"enabled": self._microphone_enabled},
        )

    def _voice_microphone_index(self):
        if hasattr(self, "audio_source_combo"):
            return int(self.audio_source_combo.currentData())
        return int(self.hardware_settings.get("audio_input_device", -1))

    def _auto_start_voice(self):
        """Enable the real microphone runtime shortly after the UI opens.

        The backend may start a little later than the Qt window, so retry a
        few times. A deliberate user click disables this automatic retry loop.
        """
        if not self._voice_autostart_enabled or self.jarvis_state:
            return
        if self._voice_toggle_pending:
            return
        self._voice_autostart_attempts += 1

        def finished(started):
            if (
                not started
                and not self.jarvis_state
                and self._voice_autostart_attempts < 10
            ):
                QTimer.singleShot(2000, self._auto_start_voice)

        self._toggle_voice_runtime(automatic=True, on_complete=finished)

    def _initialize_voice_idle(self):
        """Open with START idle even if an old backend process was left on."""
        self._microphone_enabled = True
        self._run_network_operation(
            "voice-stop",
            lambda _data: None,
            lambda _error: _ui_trace("voice.idle_stop.failed"),
        )
        self._apply_voice_ui_state(
            False, "", "Нажмите START, чтобы Jarvis начал слушать"
        )

    def _apply_voice_ui_state(self, enabled, chat_id="", status=None):
        """Reconcile sidebar, composer, microphone and backend chat binding.

        ``jarvis_state`` remains the sidebar toggle, but every voice entry point
        goes through this method so the composer/mic cannot disagree with it.
        """
        enabled = bool(enabled)
        if enabled:
            self._voice_chat_id = str(
                chat_id or getattr(self, "_voice_chat_id", "") or ""
            )
        else:
            self._voice_chat_id = ""
        self._set_assistant_ui(enabled, status)
        composer = getattr(self, "composer", None)
        if composer is not None:
            message = status or (
                "Голосовой чат активен в этом диалоге" if enabled else ""
            )
            composer.set_voice_chat_active(enabled, message)

    def _toggle_voice_runtime(self, automatic=False, on_complete=None):
        """Start/stop the real backend microphone runtime off the GUI thread."""
        if not automatic:
            self._voice_autostart_enabled = False
        if self._voice_toggle_pending:
            if on_complete is not None:
                on_complete(False)
            return
        target_enabled = not self.jarvis_state
        self._voice_toggle_pending = True
        operation = "voice-start" if target_enabled else "voice-stop"
        # Jarvis Assist speaks into the chat the user already selected.  A real
        # chat is passed explicitly; only an unpersisted draft asks the backend
        # to create a new "Голосовой разговор" session.
        current_chat = str(getattr(self, "current_chat_id", "default") or "default")
        draft_chat = current_chat.startswith("draft_")
        payload = None
        if target_enabled:
            payload = {
                "microphone_index": self._voice_microphone_index(),
                "microphone_enabled": self._microphone_enabled,
                "source": "widget" if draft_chat else "chat",
            }
            if not draft_chat:
                payload["chat_id"] = current_chat

        def success(data):
            session = data.get("voice_session") or {}
            bound_chat = str(session.get("chat_id") or "")
            enabled = bool(data.get("enabled"))
            if enabled and bound_chat:
                self._adopt_voice_chat(bound_chat)
            self._apply_voice_ui_state(
                enabled, bound_chat, data.get("last_error") or None
            )
            print(f"Jarvis {'ON' if self.jarvis_state else 'OFF'}: {data}")
            if on_complete is not None:
                on_complete(True)

        def failed(error):
            # The error text is already user-safe (api_errors classification);
            # keep it bounded so it cannot stretch the geometry-driven label.
            print(f"Voice runtime unavailable: {error}")
            self._apply_voice_ui_state(
                False, "", "Голосовой runtime недоступен — backend не отвечает"
            )
            if on_complete is not None:
                on_complete(False)

        self._run_network_operation(
            operation,
            success,
            failed,
            payload=payload,
            on_complete=lambda: setattr(self, "_voice_toggle_pending", False),
        )

    def _adopt_voice_chat(self, chat_id):
        """Select the chat the backend bound the voice session to."""
        chat_id = str(chat_id or "")
        if not chat_id or str(getattr(self, "current_chat_id", "")) == chat_id:
            return
        self.current_chat_id = chat_id
        self._refresh_active_chat_visuals()
        if hasattr(self, "chat_view"):
            self.chat_view.page().runJavaScript(
                "window.setCurrentChatId && window.setCurrentChatId("
                + json.dumps(chat_id) + ");"
            )
        self.load_history_sessions()
        self.load_chat_history()

    def _ensure_voice_chat_session(self, callback):
        """Resolve a real chat id for voice mode, creating the chat if needed."""
        chat_id = str(getattr(self, "current_chat_id", "default"))
        if not chat_id.startswith("draft_"):
            callback(chat_id)
            return

        def created(data):
            new_chat_id = str(data.get("id") or "default")
            self.current_chat_id = new_chat_id
            self.chat_view.page().runJavaScript(
                "window.setCurrentChatId && window.setCurrentChatId("
                + json.dumps(new_chat_id) + ");"
            )
            self.load_history_sessions()
            self.load_chat_history()
            callback(new_chat_id)

        def failed(_error):
            callback(None)

        self._run_network_operation(
            "session-create",
            created,
            failed,
            payload={"title": "Голосовой разговор"},
        )

    def toggle_voice_chat_from_composer(self):
        """Start the shared runtime bound to the currently open ChatStore chat."""
        if self._voice_chat_toggle_pending:
            return
        self._voice_chat_toggle_pending = True
        self._run_network_operation(
            "voice-status",
            self._voice_chat_status_ready,
            self._voice_chat_toggle_failed,
        )

    def _voice_chat_status_ready(self, status):
        active = (status or {}).get("voice_session") or {}
        if active.get("active") and active.get("source") == "chat":
            self._voice_chat_toggle_pending = False
            self.stop_voice_chat_from_composer()
            return
        self._ensure_voice_chat_session(self._voice_chat_session_ready)

    def _voice_chat_session_ready(self, chat_id):
        if not chat_id:
            self._voice_chat_toggle_failed("не удалось создать чат")
            return
        self._run_network_operation(
            "voice-session-start",
            self._voice_chat_started,
            self._voice_chat_toggle_failed,
            payload={
                "chat_id": str(chat_id),
                "microphone_index": self._voice_microphone_index(),
                "microphone_enabled": True,
                "replace": True,
            },
        )

    def _voice_chat_started(self, data):
        session = (data or {}).get("voice_session") or {}
        self._voice_chat_id = str(
            session.get("chat_id") or getattr(self, "current_chat_id", "")
        )
        self._voice_chat_toggle_pending = False
        self._apply_voice_ui_state(True, self._voice_chat_id, None)
        self.assistant_label.setText("Голосовой чат слушает этот диалог")
        self.voice_mode_overlay.show_mode()
        self.voice_mode_overlay.set_state("waiting")

    def _voice_chat_toggle_failed(self, error):
        self._voice_chat_toggle_pending = False
        self._apply_voice_ui_state(
            False, "", "Не удалось запустить голосовой чат"
        )
        self.assistant_label.setText(f"Голосовой чат: {str(error)[:120]}")

    def _open_voice_orb_calibration(self):
        """Open the visual Orb calibration surface without starting voice capture."""
        overlay = getattr(self, "voice_mode_overlay", None)
        if overlay is None or not self.voice_orb_calibration_mode:
            return
        overlay.show_mode()
        overlay.set_state("waiting")
        self.assistant_label.setText("Калибровка Orb: перетащите, измените размер и зафиксируйте")

    def stop_voice_chat_from_composer(self):
        self._stop_voice_mode_for_navigation("завершению диалога", force=True)

    def _stop_voice_mode_for_navigation(
        self, reason: str, force: bool = False, include_runtime: bool = False
    ) -> None:
        """Hide Voice Mode immediately and stop its backend session off the GUI thread."""
        overlay = getattr(self, "voice_mode_overlay", None)
        composer = getattr(self, "composer", None)
        active = bool(getattr(composer, "_voice_chat_active", False))
        if include_runtime:
            active = active or bool(
                getattr(self, "jarvis_state", False)
                or getattr(self, "_voice_chat_id", "")
            )
        visible = bool(overlay is not None and overlay.isVisible())
        if not force and not active and not visible:
            return
        self._voice_chat_toggle_pending = True
        if overlay is not None:
            overlay.hide_mode()
        if composer is not None:
            composer.set_voice_chat_active(False, f"Голосовой чат остановлен при {reason}")
        if hasattr(self, "assistant_label"):
            self.assistant_label.setText("Голосовой чат завершён и сохранён")

        def stopped(_data):
            self._voice_chat_toggle_pending = False
            self._apply_voice_ui_state(False, "", "Голосовой чат остановлен")

        def stop_failed(_error):
            self._voice_chat_toggle_pending = False
            # Do not leave the UI claiming that voice is still bound to the old
            # chat.  The next status poll will reveal if the backend is still on.
            self._apply_voice_ui_state(False, "", "Голосовой чат остановлен")
            self.assistant_label.setText(
                "Voice Mode закрыт; backend не подтвердил остановку"
            )

        self._run_network_operation(
            "voice-session-stop",
            stopped,
            stop_failed,
            on_complete=lambda: setattr(self, "_voice_chat_toggle_pending", False),
        )

    def _sync_voice_mode_overlay(self, data: dict) -> None:
        overlay = getattr(self, "voice_mode_overlay", None)
        if overlay is None or not overlay.isVisible():
            return
        phase = str(data.get("phase") or "").lower()
        try:
            last_speaking_finished_at = float(data.get("last_speaking_finished_at") or 0.0)
        except (TypeError, ValueError):
            last_speaking_finished_at = 0.0
        try:
            last_speaking_started_at = float(data.get("last_speaking_started_at") or 0.0)
        except (TypeError, ValueError):
            last_speaking_started_at = 0.0
        recently_finished = (
            last_speaking_finished_at > 0
            and 0 <= time.time() - last_speaking_finished_at <= 3.5
        )
        recently_started = (
            last_speaking_started_at > 0
            and 0 <= time.time() - last_speaking_started_at <= 12.0
            and last_speaking_started_at >= last_speaking_finished_at
        )
        if bool(data.get("speaking")) or recently_finished or recently_started or any(token in phase for token in ("говор", "отвечаю wav", "tts")):
            state = "speaking"
        elif any(token in phase for token in ("распозна", "уточня", "проверя", "выполня", "слышу", "запуска")):
            state = "processing"
        else:
            state = "waiting"
        overlay.set_state(state)
        try:
            audio_level = float(data.get("audio_level") or 0.04)
        except (TypeError, ValueError):
            audio_level = 0.04
        overlay.set_voice_activity(
            audio_level,
            "слышу" in phase or state == "speaking",
        )
        overlay.set_dialogue(
            str(data.get("last_transcript") or ""),
            str(data.get("last_response") or ""),
        )

    def _stop_voice_chat_before_switch(self, next_chat_id: str):
        """Never let a live chat session leak turns into another chat."""
        current_chat_id = str(getattr(self, "current_chat_id", "default"))
        if str(next_chat_id) == current_chat_id:
            return
        # Dictation is a separate local QThread from the backend voice-chat
        # session. Stop it here as well, otherwise its microphone callback can
        # continue after the composer has switched to another chat.
        dictation_worker = getattr(self, "_dictation_worker", None)
        dictation_thread = getattr(self, "_dictation_thread", None)
        if dictation_worker and dictation_thread and dictation_thread.isRunning():
            dictation_worker.request_cancel()
            if hasattr(self, "composer"):
                self.composer.set_voice_recording(False, "Запись остановлена при смене диалога")
            dictation_thread.quit()
            dictation_thread.wait(1500)
            self._dictation_worker = None
            self._dictation_thread = None
            self._dictation_auto_send = False
        # Voice Mode owns visual children reparented to the shell. Hide those
        # immediately and stop the backend session asynchronously.
        self._stop_voice_mode_for_navigation("смене диалога", include_runtime=True)

    def _dictation_model_path(self) -> Path:
        """Resolve the Vosk model in source and frozen layouts."""
        if getattr(sys, "frozen", False):
            root = Path(sys.executable).resolve().parent
        else:
            root = Path(__file__).resolve().parents[3]
        candidates = [
            root / "backend" / "voice_engine" / "model_small",
            root / "backend_runtime" / "_internal" / "voice_engine" / "model_small",
        ]
        for candidate in candidates:
            if candidate.is_dir():
                return candidate
        return candidates[0]

    def toggle_voice_from_composer(self):
        """Start/stop one local dictation session in the active composer."""
        _ui_trace("voice.dictation.toggle.begin")
        thread = getattr(self, "_dictation_thread", None)
        worker = getattr(self, "_dictation_worker", None)
        if thread and thread.isRunning() and worker:
            self.composer.set_voice_recording(True, "Останавливаю запись…")
            self._dictation_auto_send = True
            worker.request_stop()
            _ui_trace("voice.dictation.toggle.stop_requested")
            return

        model_path = self._dictation_model_path()
        _ui_trace("voice.dictation.model", path=str(model_path), exists=model_path.is_dir())
        generation = int(getattr(self, "_dictation_generation", 0)) + 1
        self._dictation_generation = generation
        self._dictation_thread = QThread(self)
        self._dictation_worker = VoiceDictationWorker(
            self._voice_microphone_index(),
            str(model_path),
        )
        self._dictation_auto_send = False
        self._dictation_worker.moveToThread(self._dictation_thread)
        self._dictation_thread.started.connect(self._dictation_worker.run)
        # The worker runs in its own QThread (PortAudio callbacks in yet
        # another native thread).  Measured on 24.11: even with an explicit
        # QueuedConnection PySide delivered recognized/failed into the worker
        # thread, so insert_transcript() touched QTextEdit off the GUI thread
        # and Qt6Gui.dll crashed with 0xC0000005 when recording started.
        # Follow the pattern of app.network: worker threads only enqueue,
        # and a GUI-thread QTimer applies every outcome.
        outcomes = queue.Queue()
        direct = Qt.ConnectionType.DirectConnection
        worker = self._dictation_worker
        worker.state_changed.connect(lambda state: outcomes.put(("state", state)), direct)
        worker.level_changed.connect(lambda level: outcomes.put(("level", level)), direct)
        worker.recognized.connect(lambda text: outcomes.put(("recognized", text)), direct)
        worker.failed.connect(lambda message: outcomes.put(("failed", message)), direct)
        worker.cancelled.connect(lambda: outcomes.put(("cancelled", None)), direct)
        worker.finished.connect(self._dictation_thread.quit)
        worker.finished.connect(worker.deleteLater)
        self._dictation_thread.finished.connect(self._dictation_thread.deleteLater)
        self._dictation_thread.finished.connect(
            lambda: outcomes.put(("finished", None)), direct
        )
        pump = QTimer(self)
        pump.setInterval(30)
        handlers = {
            "state": self._dictation_state_changed,
            "level": self._dictation_level_changed,
            "recognized": self._dictation_recognized,
            "failed": self._dictation_failed,
            "cancelled": lambda _value: self._dictation_cancelled(),
        }

        def drain():
            while True:
                try:
                    kind, value = outcomes.get_nowait()
                except queue.Empty:
                    return
                if kind == "finished":
                    pump.stop()
                    pump.deleteLater()
                    self._dictation_finished(generation)
                    return
                handlers[kind](value)

        pump.timeout.connect(drain)
        pump.start()
        self.composer.set_voice_recording(True, "Запрашиваю доступ к микрофону…")
        self.assistant_label.setText("Голосовой ввод готовится…")
        self._dictation_thread.start()

    @Slot()
    def cancel_voice_dictation(self):
        worker = getattr(self, "_dictation_worker", None)
        thread = getattr(self, "_dictation_thread", None)
        if worker and thread and thread.isRunning():
            worker.request_cancel()
            self.composer.set_voice_recording(True, "Отменяю запись…")

    @Slot(str)
    def _dictation_state_changed(self, state):
        if hasattr(self, "composer"):
            self.composer.set_voice_recording(True, state)
        if hasattr(self, "assistant_label"):
            self.assistant_label.setText(state)

    @Slot(float)
    def _dictation_level_changed(self, level):
        if hasattr(self, "composer"):
            self.composer.set_voice_level(level)

    @Slot(str)
    def _dictation_recognized(self, text):
        if hasattr(self, "composer"):
            self.composer.insert_transcript(text)
            self.composer.set_voice_recording(False, "Готово — текст добавлен в поле")
            # Voice dictation follows the voice-chat interaction model: once
            # the user confirms the recording, the recognized turn is sent to
            # the active chat instead of being left as an unsubmitted draft.
            if getattr(self, "_dictation_auto_send", False):
                self.composer.submit()
                self._dictation_auto_send = False
        if hasattr(self, "assistant_label"):
            self.assistant_label.setText("Голосовой текст отправлен в чат")

    @Slot(str)
    def _dictation_failed(self, message):
        _ui_trace("voice.dictation.failed", error=str(message)[:200])
        self._dictation_auto_send = False
        if hasattr(self, "composer"):
            self.composer.set_voice_recording(False, message)
        if hasattr(self, "assistant_label"):
            self.assistant_label.setText(f"Голосовой ввод: {message}")

    @Slot()
    def _dictation_cancelled(self):
        self._dictation_auto_send = False
        if hasattr(self, "composer"):
            self.composer.set_voice_recording(False, "Запись отменена")

    @Slot()
    def _dictation_finished(self, generation=None):
        # A stale QThread.finished from a previous dictation must not clear the
        # newly started worker/thread references.
        if generation is not None and int(generation) != int(
            getattr(self, "_dictation_generation", 0)
        ):
            return
        self._dictation_thread = None
        self._dictation_worker = None

    def refresh_voice_status(self):
        self.voice_status_client.poll()

    def _voice_status_failed(self, _error):
        _ui_trace("voice.status.failed")
        self._set_chat_status_dot("#ffffff", "Jarvis не онлайн")

    def _track_voice_turn_activity(self, data):
        """Move the active chat in recents once per backend voice turn."""
        metrics = data.get("last_turn_metrics") or {}
        turn_id = str(metrics.get("turn_id") or "")
        if not turn_id or turn_id == getattr(self, "_last_voice_activity_turn", ""):
            return
        transcript = str(data.get("last_transcript") or "").strip()
        response = str(data.get("last_response") or "").strip()
        if not transcript and not response:
            return
        chat_id = str(
            (data.get("voice_session") or {}).get("chat_id")
            or metrics.get("chat_id")
            or getattr(self, "_voice_chat_id", "")
            or ""
        )
        if not chat_id:
            return
        self._last_voice_activity_turn = turn_id
        if hasattr(self, "_mark_chat_activity"):
            self._mark_chat_activity(
                chat_id,
                unread=chat_id != str(getattr(self, "current_chat_id", "")),
            )

    def _apply_voice_status(self, data):
        self._update_chat_status_dot(data)
        self._track_voice_turn_activity(data)
        self._update_voice_debug(data)
        self._sync_voice_mode_overlay(data)
        if data.get("voice_model"):
            self._render_voice_model_status(data["voice_model"])
        if data.get("enabled") and data.get("conversation_worker") is False:
            # Recover an interrupted conversation worker without blocking Qt.
            # Bind the repair to the current chat: a widget-source start without
            # chat_id would create another "Голосовой разговор" on every poll.
            chat_id = str(getattr(self, "current_chat_id", "default") or "default")
            if chat_id.startswith("draft_"):
                chat_id = str(getattr(self, "_voice_chat_id", "") or "")
            payload = {
                "microphone_index": self._voice_microphone_index(),
                "microphone_enabled": self._microphone_enabled,
            }
            if chat_id and not chat_id.startswith("draft_"):
                payload["source"] = "chat"
                payload["chat_id"] = chat_id
            self.voice_status_client.ensure_worker(payload)
        enabled = bool(data.get("enabled"))
        composer_active = bool(
            getattr(getattr(self, "composer", None), "_voice_chat_active", False)
        )
        session_chat = str(
            (data.get("voice_session") or {}).get("chat_id")
            or getattr(self, "_voice_chat_id", "")
            or ""
        )
        if (
            (enabled != bool(self.jarvis_state) or enabled != composer_active)
            and not self._voice_toggle_pending
            and not self._voice_chat_toggle_pending
        ):
            # While a start/stop request is in flight the status poll can
            # observe the intermediate backend state.  Let the request
            # completion drive the button; this also keeps sidebar, composer
            # and microphone on the same confirmed backend state.
            self._apply_voice_ui_state(
                enabled, session_chat, data.get("last_error") or None
            )
        elif data.get("last_error") and self.jarvis_state:
            print(f"Voice runtime error: {data['last_error']}")
            error = str(data["last_error"])
            if error.startswith("command_action_missing:"):
                intent = error.split(":", 1)[1]
                self.assistant_label.setText(f"Команда не подключена: {intent}")
            elif error.startswith("conversation TTS:"):
                self.assistant_label.setText("Голосовой синтез недоступен")
            elif error.startswith("conversation request:"):
                self.assistant_label.setText("Не удалось получить ответ от модели")
            else:
                self.assistant_label.setText("Голосовой runtime: ошибка")
        elif self.jarvis_state and self.assistant_label.text() in {
            "Голосовой runtime: ошибка",
            "Голосовой синтез недоступен",
            "Не удалось получить ответ от модели",
        }:
            # Clear a transient provider/runtime error when the backend
            # reports that listening has recovered.
            self.assistant_label.setText(
                "JARVIS слушает..." if data.get("listening") else "Нажмите кнопку чтобы активировать JARVIS"
            )

    def _set_chat_status_dot(self, color: str, tooltip: str) -> None:
        dot = getattr(self, "chat_status_dot", None)
        if dot is None:
            return
        dot.setStyleSheet(
            "QLabel#chatStatusDot { background: %s; border-radius: 4px; min-width: 9px; max-width: 9px; "
            "min-height: 9px; max-height: 9px; }" % color
        )
        dot.setToolTip(tooltip)

    def _update_chat_status_dot(self, data: dict) -> None:
        override = getattr(self, "_chat_status_override", None)
        if override and time.monotonic() < override[2]:
            self._set_chat_status_dot(override[0], override[1])
            return
        if override:
            self._chat_status_override = None
        error = str(data.get("last_error") or "").strip()
        if error:
            self._set_chat_status_dot("#ff3b4d", f"Ошибка Jarvis: {error[:160]}")
        elif str(getattr(self, "_chat_model_confirmed", "")).strip():
            self._set_chat_status_dot("#00aaff", "Модель готова к работе")
        else:
            self._set_chat_status_dot("rgba(255,255,255,110)", "Модель ещё не готова")

    def _update_voice_debug(self, data):
        """Show the live voice handler state in the assistant page."""
        phase = data.get("phase") or ("слушаю" if data.get("listening") else "выключен")
        transcript = str(data.get("last_transcript") or "—")
        response = str(data.get("last_response") or "—")
        error = str(data.get("last_error") or "—")
        if len(response) > 420:
            response = response[:420] + "…"
        if len(error) > 240:
            error = error.splitlines()[0][:240] + "…"
        self.status_widget.set_status_text(
            f"Состояние:  {phase}\n"
            f"Слышит:     {transcript}\n"
            f"Ответ:      {response}\n"
            f"Ошибка:     {error}"
        )

    def _render_voice_model_status(self, data):
        selected = data.get("selected") or {}
        selected_id = str(
            data.get("selected_id") or selected.get("model_id") or "jarvis"
        )
        if hasattr(self, "voice_model_combo"):
            index = self.voice_model_combo.findData(selected_id)
            if index >= 0 and index != self.voice_model_combo.currentIndex():
                self.voice_model_combo.blockSignals(True)
                self.voice_model_combo.setCurrentIndex(index)
                self.voice_model_combo.blockSignals(False)
        if not hasattr(self, "voice_model_status_label"):
            return
        status = str(selected.get("status") or "Статус неизвестен")
        engine = str(selected.get("actual_engine") or selected.get("engine") or "")
        message = str(selected.get("message") or "")
        self.voice_model_status_label.setText(
            f"{status}. Фактический движок: {engine or 'не запущен'}. {message}"
        )

    def apply_voice_model_setting(self):
        if not hasattr(self, "voice_model_combo"):
            return
        model_id = str(self.voice_model_combo.currentData() or "fish_jarvis")
        self.ui_settings.setValue("voice_model_id", model_id)
        self.ui_settings.sync()

        def applied(data):
            self._render_voice_model_status(data)

        def failed(error):
            self.voice_model_status_label.setText(
                f"Выбор сохранён локально; backend недоступен: {error}"
            )

        self._run_network_operation(
            "voice-model",
            applied,
            failed,
            payload={"model_id": model_id},
        )

    def sync_voice_model(self):
        """Apply the persisted UI selection to the live backend runtime."""
        if not hasattr(self, "voice_model_combo"):
            return
        model_id = str(
            self.ui_settings.value("voice_model_id", "fish_jarvis") or "fish_jarvis"
        ).strip().lower()
        index = self.voice_model_combo.findData(model_id)
        if index < 0:
            model_id = "fish_jarvis"
            index = self.voice_model_combo.findData(model_id)
            self.ui_settings.setValue("voice_model_id", model_id)
            self.ui_settings.sync()
        if index >= 0 and index != self.voice_model_combo.currentIndex():
            self.voice_model_combo.blockSignals(True)
            self.voice_model_combo.setCurrentIndex(index)
            self.voice_model_combo.blockSignals(False)

        def applied(data):
            self._render_voice_model_status(data)

        def failed(error):
            self.voice_model_status_label.setText(
                f"Сохранённый профиль: {model_id}. Backend пока недоступен: {error}"
            )

        self._run_network_operation(
            "voice-model",
            applied,
            failed,
            payload={"model_id": model_id},
        )
