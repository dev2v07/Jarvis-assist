"""Background HTTP operations and Qt result delivery."""

from __future__ import annotations

import queue
import threading
from pathlib import Path

import requests
from PySide6.QtCore import QObject, Qt, QTimer, Signal, Slot

from api_errors import InvalidResponseError, classify_api_error, parse_json_object
from app.api import API_ROOT, API_URL
from app.diagnostics import ui_trace as _ui_trace


class NetworkOperationWorker(QObject):
    """Run bounded settings and chat I/O outside the Qt GUI thread."""

    finished = Signal(object)
    failed = Signal(str)
    failed_with = Signal(object)
    completed = Signal()

    def __init__(self, operation, payload=None, params=None):
        super().__init__()
        self.operation = str(operation)
        self.payload = payload or {}
        self.params = params or {}
        self._cancelled = threading.Event()
        self._outcomes = queue.Queue()
        self._has_failure_callback = False

    def cancel(self):
        """Stop delivering results to a destroyed owner."""
        self._cancelled.set()

    def run_async(self):
        """Run in a Python thread without emitting Qt signals from that thread.

        Signals are collected through direct connections into a thread-safe
        queue; the GUI-side QTimer drains it.  Emitting UI signals directly
        from the requests thread repeatedly aborted the process during Qt
        teardown on this Windows host.
        """
        self.finished.connect(
            lambda data: self._outcomes.put(("result", data)),
            Qt.ConnectionType.DirectConnection,
        )
        if self._has_failure_callback:
            self.failed_with.connect(
                lambda failure: self._outcomes.put(("failure", failure)),
                Qt.ConnectionType.DirectConnection,
            )
        else:
            self.failed.connect(
                lambda message: self._outcomes.put(("error", message)),
                Qt.ConnectionType.DirectConnection,
            )
        self.run()

    def take_outcome(self):
        try:
            return self._outcomes.get_nowait()
        except queue.Empty:
            return None

    @staticmethod
    def _quote(value) -> str:
        return requests.utils.quote(str(value or ""), safe="")

    @Slot()
    def run(self):
        try:
            if self.operation == "load":
                response = requests.get(f"{API_ROOT}/settings/llm", timeout=6)
            elif self.operation == "save":
                response = requests.post(f"{API_ROOT}/settings/llm", json=self.payload, timeout=12)
            elif self.operation == "test":
                response = requests.post(f"{API_ROOT}/settings/llm/test", json=self.payload, timeout=20)
            elif self.operation == "models":
                response = requests.get(f"{API_ROOT}/settings/llm/models", params=self.params, timeout=12)
            elif self.operation == "sessions":
                response = requests.get(f"{API_ROOT}/chat/sessions", timeout=4)
            elif self.operation == "history-sessions":
                response = requests.get(
                    f"{API_ROOT}/chat/sessions",
                    params={"include_archived": "true"}, timeout=4,
                )
            elif self.operation == "chat-history":
                response = requests.get(
                    f"{API_ROOT}/chat/history",
                    params=self.params, timeout=5,
                )
            elif self.operation == "chat-send":
                # Read timeout must exceed the backend turn budget
                # (JARVIS_CHAT_TURN_TIMEOUT, 240 s): the backend then always
                # answers first with a reply or an explicit 502/504 error
                # instead of the client giving up while a reply is still
                # being stored (A24-005).
                response = requests.post(API_URL, json=self.payload, timeout=(5, 300))
            elif self.operation == "chat-cancel":
                turn_id = requests.utils.quote(str(self.params.get("turn_id") or ""), safe="")
                if not turn_id:
                    raise RuntimeError("chat turn id missing")
                response = requests.post(f"{API_ROOT}/chat/cancel/{turn_id}", timeout=4)
            elif self.operation == "backup-status":
                response = requests.get(f"{API_ROOT}/backups/status", timeout=3)
            elif self.operation == "backup-run":
                response = requests.post(f"{API_ROOT}/backups/run", timeout=30)
            elif self.operation == "capabilities":
                deep = bool(self.params.get("deep", False))
                response = requests.get(
                    f"{API_ROOT}/devices/capabilities",
                    params={"probe": "true" if deep else "false"},
                    timeout=45 if deep else 6,
                )
            elif self.operation == "camera-snapshot":
                response = requests.post(
                    f"{API_ROOT}/devices/camera/snapshot",
                    params={"index": int(self.params.get("index", 0))},
                    timeout=10,
                )
            elif self.operation == "voice-session-stop":
                response = requests.post(f"{API_ROOT}/voice/session/stop", timeout=4)
            elif self.operation == "plugins":
                response = requests.get(f"{API_ROOT}/plugins", timeout=6)
            elif self.operation == "plugin-toggle":
                plugin_id = requests.utils.quote(str(self.params.get("id") or ""), safe="")
                response = requests.post(
                    f"{API_ROOT}/plugins/{plugin_id}/enabled",
                    json={"enabled": bool(self.params.get("enabled"))}, timeout=6,
                )
            elif self.operation == "home-address-save":
                response = requests.post(
                    f"{API_ROOT}/settings/home-address",
                    json={"address": str(self.payload.get("address") or "")}, timeout=15,
                )
            elif self.operation == "figma-status":
                response = requests.get(f"{API_ROOT}/figma/status", timeout=15)
            elif self.operation in {"weather", "weather-validate"}:
                city = str(self.payload.get("city", "")).strip()
                key = str(self.payload.get("api_key", "")).strip()
                if not key:
                    raise ValueError("weather key missing")
                if not city:
                    geo_response = requests.get("http://ip-api.com/json", timeout=5)
                    geo_response.raise_for_status()
                    geo_payload = parse_json_object(geo_response, operation="weather-geo")
                    city = str(geo_payload.get("city") or "").strip()
                    if not city:
                        raise InvalidResponseError(
                            "Не удалось определить город для погоды.",
                            "weather-geo: city is missing",
                        )
                response = requests.get(
                    "https://api.openweathermap.org/data/2.5/weather",
                    params={"q": city, "appid": key, "units": "metric", "lang": "ru"},
                    timeout=8,
                )
                response.raise_for_status()
                weather = parse_json_object(response, operation="weather")
                main = weather.get("main")
                entries = weather.get("weather")
                if (
                    not isinstance(main, dict)
                    or not isinstance(entries, list)
                    or not entries
                    or not isinstance(entries[0], dict)
                ):
                    raise InvalidResponseError(
                        "Сервис погоды вернул неожиданный ответ.",
                        "weather: unexpected payload shape",
                    )
                temperature = main.get("temp")
                if not isinstance(temperature, (int, float)):
                    raise InvalidResponseError(
                        "Сервис погоды вернул неожиданный ответ.",
                        "weather: temp is not numeric",
                    )
                entry = entries[0]
                self.finished.emit({
                    "ok": True,
                    "city": city.split(",", 1)[0].strip(),
                    "temp": round(temperature),
                    "description": str(entry.get("description") or ""),
                    "condition_id": entry.get("id"),
                    "icon_code": entry.get("icon"),
                })
                return
            elif self.operation == "weather-open-meteo":
                # OpenWeather is used when the user configured a key. Without
                # one, use Open-Meteo's public endpoint and the configured
                # city; never infer a precise location.
                city = str(self.payload.get("city", "")).strip() or "Мурино"
                geo = requests.get(
                    "https://geocoding-api.open-meteo.com/v1/search",
                    params={"name": city, "count": 1, "language": "ru", "format": "json"},
                    timeout=7,
                )
                geo.raise_for_status()
                geo_payload = parse_json_object(geo, operation="weather-geo")
                places = geo_payload.get("results")
                if not isinstance(places, list) or not places or not isinstance(places[0], dict):
                    raise InvalidResponseError(
                        "Город для погоды не найден.",
                        "weather-geo: no results",
                    )
                place = places[0]
                latitude = place.get("latitude")
                longitude = place.get("longitude")
                if not isinstance(latitude, (int, float)) or not isinstance(longitude, (int, float)):
                    raise InvalidResponseError(
                        "Город для погоды не найден.",
                        "weather-geo: coordinates missing",
                    )
                response = requests.get(
                    "https://api.open-meteo.com/v1/forecast",
                    params={
                        "latitude": latitude,
                        "longitude": longitude,
                        "current": "temperature_2m,weather_code",
                        "timezone": "auto",
                    },
                    timeout=8,
                )
                response.raise_for_status()
                forecast = parse_json_object(response, operation="weather")
                current = forecast.get("current")
                if not isinstance(current, dict) or not isinstance(current.get("temperature_2m"), (int, float)):
                    raise InvalidResponseError(
                        "Сервис погоды вернул неожиданный ответ.",
                        "weather: temperature missing",
                    )
                code = int(current.get("weather_code") or 0)
                descriptions = {
                    0: ("ясно", 800, "01d"),
                    1: ("малооблачно", 801, "02d"),
                    2: ("переменная облачность", 802, "03d"),
                    3: ("пасмурно", 803, "04d"),
                    45: ("туман", 741, "50d"),
                    48: ("изморозь", 741, "50d"),
                    51: ("слабая морось", 300, "09d"),
                    53: ("морось", 301, "09d"),
                    55: ("сильная морось", 302, "09d"),
                    61: ("небольшой дождь", 500, "10d"),
                    63: ("дождь", 501, "10d"),
                    65: ("сильный дождь", 502, "10d"),
                    71: ("небольшой снег", 600, "13d"),
                    73: ("снег", 601, "13d"),
                    75: ("сильный снег", 602, "13d"),
                    77: ("снежная крупа", 611, "13d"),
                    80: ("ливень", 521, "09d"),
                    81: ("сильный ливень", 522, "09d"),
                    82: ("очень сильный ливень", 522, "09d"),
                    85: ("снегопад", 621, "13d"),
                    86: ("сильный снегопад", 622, "13d"),
                    95: ("гроза", 211, "11d"),
                    96: ("гроза с градом", 212, "11d"),
                    99: ("сильная гроза с градом", 212, "11d"),
                }
                description, condition_id, icon_code = descriptions.get(code, ("нет данных", 800, "01d"))
                self.finished.emit({
                    "ok": True,
                    "city": str(place.get("name") or city).split(",", 1)[0].strip(),
                    "temp": round(float(current["temperature_2m"])),
                    "description": description,
                    "condition_id": condition_id,
                    "icon_code": icon_code,
                })
                return
            elif self.operation == "voice-microphone":
                response = requests.post(
                    f"{API_ROOT}/voice/microphone", json=self.payload, timeout=3
                )
            elif self.operation == "voice-start":
                response = requests.post(
                    f"{API_ROOT}/voice/start", json=self.payload, timeout=4
                )
            elif self.operation == "voice-stop":
                response = requests.post(f"{API_ROOT}/voice/stop", timeout=4)
            elif self.operation == "voice-status":
                response = requests.get(f"{API_ROOT}/voice/status", timeout=3)
            elif self.operation == "voice-settings-load":
                response = requests.get(f"{API_ROOT}/voice/settings", timeout=3)
            elif self.operation == "voice-settings-save":
                response = requests.post(
                    f"{API_ROOT}/voice/settings", json=self.payload, timeout=4
                )
            elif self.operation == "voice-session-start":
                response = requests.post(
                    f"{API_ROOT}/voice/session/start", json=self.payload, timeout=5
                )
            elif self.operation == "session-create":
                response = requests.post(
                    f"{API_ROOT}/chat/sessions", json=self.payload, timeout=4
                )
            elif self.operation == "session-pin":
                chat_id = self._quote(self.params.get("chat_id"))
                response = requests.post(
                    f"{API_ROOT}/chat/sessions/{chat_id}/pin", timeout=4
                )
            elif self.operation == "session-rename":
                chat_id = self._quote(self.params.get("chat_id"))
                response = requests.patch(
                    f"{API_ROOT}/chat/sessions/{chat_id}",
                    json={"title": str(self.params.get("title") or "")},
                    timeout=4,
                )
            elif self.operation == "session-clear":
                chat_id = self._quote(self.params.get("chat_id"))
                response = requests.delete(
                    f"{API_ROOT}/chat/sessions/{chat_id}/messages", timeout=4
                )
            elif self.operation == "session-delete":
                chat_id = self._quote(self.params.get("chat_id"))
                response = requests.delete(
                    f"{API_ROOT}/chat/sessions/{chat_id}", timeout=4
                )
            elif self.operation == "session-archive":
                chat_id = self._quote(self.params.get("chat_id"))
                response = requests.post(
                    f"{API_ROOT}/chat/sessions/{chat_id}/archive", timeout=4
                )
            elif self.operation == "message-reaction":
                message_id = self._quote(self.params.get("message_id"))
                response = requests.post(
                    f"{API_ROOT}/chat/messages/{message_id}/reaction",
                    json={
                        "reaction": str(self.payload.get("reaction") or ""),
                        "actor": "user",
                    },
                    timeout=3,
                )
            elif self.operation == "message-pin":
                message_id = self._quote(self.params.get("message_id"))
                response = requests.post(
                    f"{API_ROOT}/chat/messages/{message_id}/pin", timeout=3
                )
            elif self.operation == "hardware-settings":
                response = requests.post(
                    f"{API_ROOT}/hardware/settings", json=self.payload, timeout=2
                )
            elif self.operation == "voice-model":
                response = requests.post(
                    f"{API_ROOT}/voice/model", json=self.payload, timeout=3
                )
            elif self.operation == "media-probe":
                attachment = self._quote(self.params.get("attachment_id"))
                probe = requests.get(
                    f"{API_ROOT}/api/media/{attachment}", stream=True, timeout=20
                )
                try:
                    probe.raise_for_status()
                    disposition = probe.headers.get("Content-Disposition", "")
                    filename = str(
                        self.params.get("fallback_name") or attachment
                    )
                    if "filename*=" in disposition:
                        filename = (
                            disposition.split("filename*=UTF-8''", 1)[-1]
                            .strip('"; ')
                            or filename
                        )
                    if not self._cancelled.is_set():
                        self.finished.emit({"filename": filename})
                finally:
                    probe.close()
                return
            elif self.operation == "media-download":
                attachment = self._quote(self.params.get("attachment_id"))
                raw_target = str(self.params.get("target_path") or "").strip()
                if not raw_target:
                    raise RuntimeError("media target path missing")
                target = Path(raw_target)
                stream = requests.get(
                    f"{API_ROOT}/api/media/{attachment}", stream=True, timeout=20
                )
                try:
                    stream.raise_for_status()
                    written = 0
                    with target.open("wb") as destination:
                        for chunk in stream.iter_content(chunk_size=1024 * 128):
                            if chunk:
                                destination.write(chunk)
                                written += len(chunk)
                    if not self._cancelled.is_set():
                        self.finished.emit({"path": str(target), "bytes": written})
                finally:
                    stream.close()
                return
            else:
                raise RuntimeError(f"Неизвестная операция: {self.operation}")
            response.raise_for_status()
            payload = parse_json_object(response, operation=self.operation)
            _ui_trace("provider.worker.success", operation=self.operation, status=response.status_code)
            if not self._cancelled.is_set():
                self.finished.emit(payload)
        except Exception as error:
            failure = classify_api_error(error)
            _ui_trace(
                "provider.worker.failed",
                operation=self.operation,
                error=type(error).__name__,
                kind=failure.kind,
                status=failure.status,
                technical=failure.technical,
            )
            if not self._cancelled.is_set():
                self.failed.emit(failure.user_message)
                self.failed_with.emit(failure)
        finally:
            # Use the canonical worker -> deleteLater/quit sequence from the
            # worker thread. Removing Python references from thread.finished
            # while another HTTPS worker was still active caused a native
            # PySide/ucrtbase lifetime race during startup.
            self.completed.emit()


class NetworkOperationBridge(QObject):
    """Deliver worker results back to the GUI thread safely."""

    completed = Signal()

    def __init__(self, callback, error_callback, completion_callback=None, job_token=None, parent=None, failure_callback=None):
        super().__init__(parent)
        self.callback = callback
        self.error_callback = error_callback
        self.completion_callback = completion_callback
        self.job_token = job_token
        self.failure_callback = failure_callback

    def detach(self):
        """Owner was destroyed: deliver nothing into its widgets."""
        self.callback = None
        self.error_callback = None
        self.failure_callback = None

    def _complete(self):
        try:
            if self.completion_callback:
                self.completion_callback(self.job_token)
        finally:
            self.completed.emit()
            self.deleteLater()

    @Slot(object)
    def handle_result(self, data):
        try:
            if self.callback:
                self.callback(data)
        except Exception:
            if self.error_callback:
                self.error_callback("ошибка обработки ответа backend")
        finally:
            self._complete()

    @Slot(str)
    def handle_error(self, error):
        try:
            if self.error_callback:
                self.error_callback(error)
        finally:
            self._complete()

    @Slot(object)
    def handle_failure(self, failure):
        try:
            if self.failure_callback:
                self.failure_callback(failure)
        finally:
            self._complete()


def start_network_operation(
    owner, operation, callback, error_callback, jobs, *, payload=None, params=None,
    completion_callback=None, failure_callback=None,
):
    """Run requests work in a Python thread and marshal only results into Qt.

    QThread-owned Python QObject teardown repeatedly crashed in shiboken6 on this
    Windows host. Requests does not require a Qt thread; keeping its worker as a
    normal Python thread leaves only the result delivery on the GUI event loop.
    """
    job_token = object()
    worker = NetworkOperationWorker(operation, payload=payload, params=params)
    worker._has_failure_callback = failure_callback is not None

    def release(token):
        try:
            timer.stop()
        except RuntimeError:
            pass
        worker.deleteLater()
        jobs[:] = [job for job in jobs if len(job) < 4 or job[3] is not token]
        _ui_trace("network_job.finished", operation=operation, active_jobs=len(jobs))
        if completion_callback:
            completion_callback(token)

    # Keep the bridge alive independently of the requesting widget.  When the
    # owner dialog is destroyed while its request is in flight, Qt must not
    # delete the bridge out from under a queued cross-thread signal.
    bridge = NetworkOperationBridge(
        callback, error_callback, release, job_token, None, failure_callback
    )
    # Explicit queued connections guarantee UI callbacks run in the GUI thread
    # even though requests.run() is invoked from a Python threading.Thread.
    timer = QTimer(owner)
    timer.setInterval(15)
    worker._poll_timer = timer

    def deliver():
        outcome = worker.take_outcome()
        if outcome is None:
            return
        timer.stop()
        kind, value = outcome
        if kind == "result":
            bridge.handle_result(value)
        elif kind == "error":
            bridge.handle_error(value)
        else:
            bridge.handle_failure(value)

    timer.timeout.connect(deliver)
    destroyed = getattr(owner, "destroyed", None)
    if destroyed is not None:
        destroyed.connect(timer.stop)
        destroyed.connect(worker.cancel)
        destroyed.connect(bridge.detach)
    thread = threading.Thread(
        target=worker.run_async,
        name=f"jarvis-network-{operation}",
        daemon=True,
    )
    jobs.append((thread, worker, bridge, job_token))
    _ui_trace("network_job.started", operation=operation, active_jobs=len(jobs))
    timer.start()
    thread.start()
    return thread, worker, bridge


def short_model_list(models, limit: int = 3, max_chars: int = 120) -> str:
    """Compact model list for status labels so long ids cannot resize windows."""

    names = [str(item) for item in (models or []) if str(item or "").strip()]
    head = ", ".join(names[:limit])
    suffix = f" … (всего {len(names)})" if len(names) > limit else ""
    if len(head) + len(suffix) > max_chars:
        head = head[: max(0, max_chars - len(suffix) - 1)].rstrip() + "…"
    return (head + suffix)[:max_chars]
