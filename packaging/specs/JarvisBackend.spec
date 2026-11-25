# -*- mode: python ; coding: utf-8 -*-
"""Jarvis backend one-dir spec (Python 3.11.9, project venv)."""

from pathlib import Path

from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).resolve().parents[1]
backend = ROOT / "backend"

datas = [
    (str(backend / "voice_engine" / "model_small"), "voice_engine/model_small"),
    (str(backend / "voice_engine" / "sound"), "voice_engine/sound"),
    (str(backend / "voice_engine" / "commands.yaml"), "voice_engine"),
    # Publisher public key for offline Lite/PRO license keys.
    (str(backend / "services" / "license_public_key.txt"), "services"),
]
binaries = []
hiddenimports = ["vosk", "cryptography.hazmat.primitives.asymmetric.ed25519"]
tmp_ret = collect_all("vosk")
datas += tmp_ret[0]
binaries += tmp_ret[1]
hiddenimports += tmp_ret[2]

# VoiceRuntime lazily imports Silero VAD. PyInstaller does not see the nested
# data package when the import is inside a guarded runtime path; without it the
# frozen voice session fails after stop with ModuleNotFoundError:
# No module named 'silero_vad.data'.
hiddenimports += ["silero_vad", "silero_vad.data"]
tmp_ret = collect_all("silero_vad")
datas += tmp_ret[0]
binaries += tmp_ret[1]
hiddenimports += tmp_ret[2]

a = Analysis(
    [str(backend / "main.py")],
    pathex=[str(backend)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # Coqui TTS/trainer are an optional XTTS fallback; the selected Fish Audio
    # path does not need them.  Their top-level packages read VERSION files at
    # import time and cannot be reliably bundled without shipping their whole
    # training tree.  voice_engine/tts.py handles the ImportError explicitly.
    excludes=["TTS", "trainer"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="JarvisBackend",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="JarvisBackend",
)
