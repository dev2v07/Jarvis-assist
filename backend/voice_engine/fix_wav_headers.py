"""Rewrite Fish "streaming" WAV headers (RIFF/data size 0xFFFFFFxx) as plain PCM_16.

soundfile reads such files, but Windows PlaySound and some players do not.
Only files with a broken size field are rewritten; audio content is unchanged.

    python backend/voice_engine/fix_wav_headers.py <folder> [<folder> ...]
"""

from __future__ import annotations

import struct
import sys
import tempfile
from pathlib import Path

import soundfile as sf


def needs_fix(path: Path) -> bool:
    head = path.read_bytes()[:44]
    if len(head) < 12 or head[:4] != b"RIFF":
        return False
    riff_size = struct.unpack("<I", head[4:8])[0]
    return riff_size >= 0xFFFFFF00 or riff_size + 8 != path.stat().st_size


def fix(path: Path) -> None:
    data, rate = sf.read(str(path), dtype="int16")
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False, dir=path.parent) as handle:
        temp = Path(handle.name)
    try:
        sf.write(str(temp), data, rate, subtype="PCM_16")
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def main(folders: list[str]) -> int:
    fixed = checked = 0
    for folder in folders:
        for path in Path(folder).rglob("*.wav"):
            checked += 1
            try:
                if needs_fix(path):
                    fix(path)
                    fixed += 1
            except Exception as error:
                print(f"SKIP {path.name}: {type(error).__name__}")
    print(f"checked={checked} fixed={fixed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
