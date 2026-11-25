"""Start the local backend and the PySide6 desktop client together."""

from __future__ import annotations

import os
import ctypes
import subprocess
import sys
import time
import traceback
from pathlib import Path

import requests


def _install_crash_log() -> None:
    """Persist frozen-launch exceptions because the GUI build has no console."""
    log_dir = Path(os.getenv("LOCALAPPDATA", Path.home())) / "Jarvis Assist"
    log_path = log_dir / "launcher_crash.log"

    def _hook(exc_type, exc_value, exc_traceback):
        try:
            log_dir.mkdir(parents=True, exist_ok=True)
            with log_path.open("a", encoding="utf-8") as stream:
                stream.write("\n--- Jarvis launcher crash ---\n")
                traceback.print_exception(exc_type, exc_value, exc_traceback, file=stream)
        except Exception:
            pass
        sys.__excepthook__(exc_type, exc_value, exc_traceback)

    sys.excepthook = _hook


_install_crash_log()

# pythonw (desktop shortcut) has no console streams; libraries that write to
# or inspect sys.stdout/sys.stderr must not crash the windowed UI.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")


def _write_launch_diagnostic(stage: str) -> None:
    """Write non-secret interpreter facts for isolated runtime diagnostics."""
    raw_path = os.getenv("JARVIS_LAUNCH_DIAGNOSTIC", "").strip()
    if not raw_path:
        return
    try:
        path = Path(raw_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as stream:
            stream.write(
                f"stage={stage} executable={sys.executable} prefix={sys.prefix} "
                f"base_prefix={sys.base_prefix} cwd={Path.cwd()}\n"
            )
    except OSError:
        pass

# PyInstaller keeps PySide6's Qt DLLs in a subdirectory. Register that
# directory before importing QtCore so Windows cannot resolve an incompatible
# Qt6Core.dll from another Python/Qt installation on PATH.
if getattr(sys, "frozen", False):
    _qt_base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    _qt_dll_handles = []
    _qt_loaded_handles = []
    for _qt_dll_dir in (
        _qt_base / "PySide6",
        _qt_base / "_internal" / "PySide6",
        Path(sys.executable).resolve().parent / "_internal" / "PySide6",
    ):
        if _qt_dll_dir.is_dir():
            # Keep handles alive for the whole process; otherwise Windows
            # removes the DLL search directories before QtCore imports.
            _qt_dll_handles.append(os.add_dll_directory(str(_qt_dll_dir)))
            _qt_core = _qt_dll_dir / "Qt6Core.dll"
            if _qt_core.is_file():
                # PySide6's QtCore.pyd may otherwise resolve Qt6Core.dll from
                # another Qt installation before the bundled DLL directory is
                # consulted, producing ERROR_PROC_NOT_FOUND on Windows.
                _qt_loaded_handles.append(ctypes.WinDLL(str(_qt_core)))

try:
    from PySide6.QtCore import QLockFile
except Exception:
    # Keep the original traceback in the local crash log before re-raising so
    # a windowed PyInstaller build remains diagnosable on another PC.
    sys.excepthook(*sys.exc_info())
    raise

ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FROZEN_BACKEND = ROOT / "backend_runtime"
API_BASE_URL = os.getenv(
    "JARVIS_API_BASE_URL",
    f"http://127.0.0.1:{os.getenv('JARVIS_API_PORT', '8000')}",
).rstrip("/")
# Keep the desktop API client on the same port as the backend this launcher
# owns.  Without this, a non-default JARVIS_API_PORT started a backend on one
# port while app.api still talked to a stale :8000 instance.
os.environ["JARVIS_API_BASE_URL"] = API_BASE_URL
HEALTH_URL = f"{API_BASE_URL}/health"
VOICE_MODELS_URL = f"{API_BASE_URL}/voice/models"


def backend_start_timeout() -> float:
    """Cold start of the full backend (agents, voice, Ollama warm-up) measured
    31 s on the owner's PC; the old fixed 25 s made the launcher kill a
    healthy backend and exit with code 2.  Override with
    JARVIS_BACKEND_START_TIMEOUT."""
    try:
        return max(5.0, float(os.getenv("JARVIS_BACKEND_START_TIMEOUT", "120")))
    except ValueError:
        return 120.0


def wait_for_backend(timeout: float = 25.0, process=None) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process is not None and process.poll() is not None:
            # The child already exited; waiting longer cannot help.
            return False
        try:
            if requests.get(HEALTH_URL, timeout=3.0).ok:
                return True
        except requests.RequestException:
            pass
        time.sleep(0.25)
    return False


def backend_has_current_voice_registry() -> bool:
    """Reject an orphaned backend from an older Jarvis launch."""
    try:
        payload = requests.get(VOICE_MODELS_URL, timeout=1.0).json()
        model_ids = {str(item.get("model_id")) for item in payload.get("models", [])}
        return {"jarvis", "fish_jarvis", "fish_dean"}.issubset(model_ids)
    except (requests.RequestException, ValueError, AttributeError):
        return False


def _expected_data_home() -> Path:
    override = str(os.getenv("JARVIS_DATA_HOME", "") or "").strip()
    if override:
        return Path(override).expanduser()
    if getattr(sys, "frozen", False):
        local_appdata = str(os.getenv("LOCALAPPDATA", "") or "").strip()
        base = Path(local_appdata) if local_appdata else Path.home() / "AppData" / "Local"
        return base / "Jarvis Assistant" / "data"
    return BACKEND / "data"


def _same_path(left, right) -> bool:
    try:
        return os.path.normcase(str(Path(left).resolve())) == os.path.normcase(str(Path(right).resolve()))
    except (OSError, TypeError, ValueError):
        return False


def backend_identity_matches() -> bool:
    """Reuse a running backend only if it is this checkout/build and data home.

    A healthy process on the port used to be adopted even when it came from
    another Python, another checkout or another data directory (A24-004),
    so the UI silently worked with foreign data.
    """
    try:
        identity = requests.get(HEALTH_URL, timeout=5.0).json().get("backend") or {}
    except (requests.RequestException, ValueError, AttributeError):
        return False
    if identity.get("service") != "jarvis-backend":
        return False
    frozen = bool(getattr(sys, "frozen", False))
    if bool(identity.get("frozen")) != frozen:
        return False
    if not frozen and not _same_path(identity.get("backend_root", ""), BACKEND):
        return False
    return _same_path(identity.get("data_home", ""), _expected_data_home())


def default_port_listener() -> str | None:
    """Return the PID occupying the configured local API port, if any."""
    if os.name != "nt":
        return None
    port = os.getenv("JARVIS_API_PORT", "8000")
    try:
        output = subprocess.check_output(
            ["netstat", "-ano", "-p", "tcp"],
            text=True,
            stderr=subprocess.DEVNULL,
        )
        for line in output.splitlines():
            fields = line.split()
            if len(fields) >= 5 and fields[1].endswith(f":{port}") and fields[3] == "LISTENING":
                return fields[4]
    except (OSError, subprocess.SubprocessError):
        return None
    return None


def _is_jarvis_backend_process(pid: int) -> bool:
    """True only for a Jarvis backend process (backend/main.py or JarvisBackend.exe)."""
    try:
        import psutil

        process = psutil.Process(int(pid))
        command = " ".join(process.cmdline()).replace("/", "\\").lower()
        name = process.name().lower()
    except Exception:
        return False
    if name == "jarvisbackend.exe":
        return True
    return "python" in name and command.rstrip().endswith("backend\\main.py")


def stop_stale_backend(pid: int, timeout: float = 8.0) -> bool:
    """Stop an orphaned Jarvis backend left by an earlier launch.

    Called only after this launcher holds the single-instance lock, so no
    live Jarvis window owns that backend.  Foreign processes are never
    touched.  The venv launcher parent of a dev backend exits with its child.
    """
    if not _is_jarvis_backend_process(pid):
        return False
    try:
        import psutil

        process = psutil.Process(int(pid))
        parents = [p for p in process.parents()[:1] if _is_jarvis_backend_process(p.pid)]
        for target in [process, *parents]:
            target.terminate()
        _gone, alive = psutil.wait_procs([process, *parents], timeout=timeout)
        for target in alive:
            target.kill()
    except Exception:
        return False
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if default_port_listener() is None:
            return True
        time.sleep(0.2)
    return default_port_listener() is None


def _console_python(executable: str) -> str:
    """python.exe next to pythonw.exe for the backend.

    Under pythonw (desktop shortcut) sys.stdout/stderr are None, and the
    backend's startup prints/warnings crash it with exit code 1.  The backend
    still gets no visible window (CREATE_NO_WINDOW).
    """
    path = Path(executable)
    if path.name.lower() == "pythonw.exe":
        console = path.with_name("python.exe")
        if console.is_file():
            return str(console)
    return executable


def _show_launch_error(text: str) -> None:
    """A windowed launch has no console: show why Jarvis did not open."""
    print(text, file=sys.stderr)
    if os.name == "nt" and os.getenv("JARVIS_LAUNCHER_SILENT") != "1":
        try:
            ctypes.windll.user32.MessageBoxW(None, text, "Jarvis", 0x10)
        except Exception:
            pass


def main() -> int:
    _write_launch_diagnostic("launcher-start")
    # The launcher owns one interpreter for both backend and desktop UI.  A
    # split runtime (backend venv + unrelated system Python) produces a
    # seemingly healthy API while the Qt client fails later with a missing
    # PySide6 import.  Fail early with an actionable diagnostic instead.
    try:
        import PySide6  # noqa: F401
    except ImportError as exc:
        print(
            "Jarvis UI dependencies are missing in the selected Python "
            f"interpreter ({sys.executable}): {exc}. "
            "Install backend/requirements-optional.txt in this same environment.",
            file=sys.stderr,
        )
        return 3

    lock_path = Path(os.getenv("LOCALAPPDATA", Path.home())) / "Jarvis Assist" / "jarvis.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    instance_lock = QLockFile(str(lock_path))
    instance_lock.setStaleLockTime(0)
    if not instance_lock.tryLock(100):
        # Another Jarvis is already running.  Ask that instance to restore its
        # window instead of starting a second backend/UI/tray process.
        try:
            from instance_activation import request_existing_instance_activation

            for _attempt in range(4):
                if request_existing_instance_activation(timeout_ms=1200):
                    break
                time.sleep(0.15)
        except Exception:
            pass
        return 0

    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join([str(BACKEND), env.get("PYTHONPATH", "")]).rstrip(os.pathsep)
    if getattr(sys, "frozen", False):
        backend_command = [str(FROZEN_BACKEND / "JarvisBackend.exe")]
        backend_cwd = FROZEN_BACKEND
    else:
        backend_command = [_console_python(sys.executable), str(BACKEND / "main.py")]
        backend_cwd = BACKEND
    backend_process = None
    reused_backend = False
    try:
        listener_pid = default_port_listener()
        if listener_pid or wait_for_backend(timeout=1.0):
            # We hold the single-instance lock, so a backend already on the
            # port has no live window: it is left over from an earlier launch
            # (crash, killed launcher) and may run old code.  Replace it.
            # JARVIS_REUSE_BACKEND=1 keeps the old adopt-if-identical behaviour
            # for a backend started on purpose (development).
            reuse = os.getenv("JARVIS_REUSE_BACKEND") == "1"
            if reuse and backend_identity_matches() and backend_has_current_voice_registry():
                reused_backend = True
            elif listener_pid and stop_stale_backend(int(listener_pid)):
                _write_launch_diagnostic(f"stale-backend-stopped pid={listener_pid}")
            else:
                _show_launch_error(
                    "Порт API Jarvis занят другой программой "
                    f"(PID {listener_pid or 'неизвестен'}). Закройте её и запустите Jarvis снова."
                )
                return 4
        if not reused_backend:
            backend_process = subprocess.Popen(
                backend_command,
                cwd=str(backend_cwd),
                env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        if not wait_for_backend(timeout=backend_start_timeout(), process=backend_process):
            if backend_process and backend_process.poll() is None:
                backend_process.terminate()
            _show_launch_error("Сервер Jarvis не запустился. Подробности в журнале backend\\logs.")
            return 2
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        _write_launch_diagnostic("before-ui-import")
        from jarvis_ui import main as desktop_main
        return int(desktop_main() or 0)
    finally:
        if backend_process and backend_process.poll() is None:
            backend_process.terminate()
            try:
                backend_process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                backend_process.kill()


if __name__ == "__main__":
    raise SystemExit(main())

