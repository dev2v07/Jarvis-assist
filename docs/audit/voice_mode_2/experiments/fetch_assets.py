"""Download research assets for E3/E4 into the isolated .research folder.

Run with .research\\venv python.  Everything goes to .research/models; nothing
in Jarvis is touched.  Model cards / licence files are downloaded too.
"""

from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

from huggingface_hub import hf_hub_download

ROOT = Path(sys.argv[1]).resolve()
MODELS = ROOT / ".research" / "models"
MODELS.mkdir(parents=True, exist_ok=True)


def piper():
    for voice in ("denis", "dmitri", "irina", "ruslan"):
        base = f"ru/ru_RU/{voice}/medium/ru_RU-{voice}-medium"
        for suffix in (".onnx", ".onnx.json"):
            hf_hub_download("rhasspy/piper-voices", base + suffix, local_dir=MODELS / "piper")
        try:
            hf_hub_download("rhasspy/piper-voices", f"ru/ru_RU/{voice}/medium/MODEL_CARD", local_dir=MODELS / "piper")
        except Exception as error:
            print("no model card for", voice, type(error).__name__)
        print("piper", voice, "ok")


def kokoro():
    target = MODELS / "kokoro"
    target.mkdir(exist_ok=True)
    for name in ("kokoro-v1.0.onnx", "voices-v1.0.bin"):
        path = target / name
        if not path.exists():
            url = f"https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/{name}"
            urllib.request.urlretrieve(url, path)
        print("kokoro", name, path.stat().st_size)


def speaker_encoder():
    target = MODELS / "speaker"
    target.mkdir(exist_ok=True)
    name = "wespeaker_en_voxceleb_resnet34.onnx"
    path = target / name
    if not path.exists():
        url = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/{name}"
        urllib.request.urlretrieve(url, path)
    print("speaker encoder", path.stat().st_size)


if __name__ == "__main__":
    for step in (piper, kokoro, speaker_encoder):
        try:
            step()
        except Exception as error:
            print(step.__name__, "FAILED", type(error).__name__, str(error)[:200])
