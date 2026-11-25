"""E5: Jarvis Voice with the network cut at the socket level.

Every outgoing connection from this process to a non-loopback address is
refused and logged (host, port, Python stack).  Loopback (Ollama on
127.0.0.1, sound devices) keeps working.  Then the normal Phase C bench runs
(real VoiceRuntime, VAD, Vosk, Ollama, selected TTS, MiniFuse loop) on an
isolated profile.  This proves which components really need the network.

Limits: only this process is cut (Ollama itself is a separate local service);
a real cable/Wi-Fi disconnect remains part of live acceptance.

Usage: python e5_offline.py <label> [voice_bench args...]
"""

from __future__ import annotations

import ipaddress
import json
import socket
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOG = []
_real_connect = socket.socket.connect
_real_connect_ex = socket.socket.connect_ex
_real_getaddrinfo = socket.getaddrinfo


def _is_local(host) -> bool:
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return str(host).lower() in {"localhost"}


def _record(kind, host, port):
    stack = [f"{f.filename.split('Jarvis')[-1]}:{f.lineno} {f.name}" for f in traceback.extract_stack()[-12:-2]]
    LOG.append({"t": round(time.time(), 2), "kind": kind, "host": str(host), "port": port, "stack": stack})


def guarded_connect(self, address):
    host, port = (address[0], address[1]) if isinstance(address, tuple) else (address, None)
    if not _is_local(host):
        _record("connect", host, port)
        raise OSError(10051, "network blocked by E5 offline test")
    return _real_connect(self, address)


def guarded_connect_ex(self, address):
    host, port = (address[0], address[1]) if isinstance(address, tuple) else (address, None)
    if not _is_local(host):
        _record("connect_ex", host, port)
        return 10051
    return _real_connect_ex(self, address)


def guarded_getaddrinfo(host, *args, **kwargs):
    if host and not _is_local(host) and str(host) not in {"127.0.0.1", "::1"}:
        _record("dns", host, args[0] if args else None)
        raise socket.gaierror(11001, "DNS blocked by E5 offline test")
    return _real_getaddrinfo(host, *args, **kwargs)


socket.socket.connect = guarded_connect
socket.socket.connect_ex = guarded_connect_ex
socket.getaddrinfo = guarded_getaddrinfo

if __name__ == "__main__":
    label = sys.argv[1]
    sys.argv = [str(HERE.parent / "bench" / "voice_bench.py"), "--label", label] + sys.argv[2:]
    sys.path.insert(0, str(HERE.parent / "bench"))
    import os  # noqa: E402

    import voice_bench  # noqa: E402

    if os.environ.get("E5_VOICE_MODEL"):  # in-process only; the user's saved voice is not changed
        sys.path.insert(0, str(HERE.parents[3] / "backend"))
        from voice_engine import tts as _tts  # noqa: E402

        _tts._voice_models.select(os.environ["E5_VOICE_MODEL"])
        print("E5 voice model:", _tts._voice_models.selected_id, flush=True)
    try:
        voice_bench.main()
    finally:
        out = HERE / "e5" / f"{label}_network_log.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        hosts = {}
        for entry in LOG:
            hosts[entry["host"]] = hosts.get(entry["host"], 0) + 1
        out.write_text(json.dumps({"blocked_attempts": len(LOG), "hosts": hosts, "log": LOG[:40]},
                                  ensure_ascii=False, indent=2), encoding="utf-8")
        print("NETWORK", json.dumps({"blocked_attempts": len(LOG), "hosts": hosts}, ensure_ascii=False))
