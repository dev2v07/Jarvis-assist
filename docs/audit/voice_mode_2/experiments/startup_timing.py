"""Backend start-up timing: process start -> /health OK (isolated port)."""

import os
import subprocess
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[4]
PORT = sys.argv[1] if len(sys.argv) > 1 else "8799"
env = dict(os.environ, JARVIS_API_PORT=PORT, PYTHONPATH=str(ROOT / "backend"))
began = time.perf_counter()
proc = subprocess.Popen([sys.executable, str(ROOT / "backend" / "main.py")], cwd=str(ROOT / "backend"), env=env,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
try:
    while time.perf_counter() - began < 180:
        if proc.poll() is not None:
            print("EXITED", proc.returncode)
            break
        try:
            if requests.get(f"http://127.0.0.1:{PORT}/health", timeout=1).ok:
                print("HEALTH_S", round(time.perf_counter() - began, 1))
                break
        except requests.RequestException:
            pass
        time.sleep(0.2)
finally:
    proc.terminate()
    try:
        proc.wait(10)
    except subprocess.TimeoutExpired:
        proc.kill()
