"""Keep generate_bible_audio.py running until every chapter is done (restarts after a crash or kill).

    backend\\jarvis_env\\Scripts\\python.exe -u backend\\voice_engine\\run_bible_audio_forever.py
Log: logs/bible_audio.log (appended). Stop: create logs/bible_audio.stop or end this process tree.
"""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOG = ROOT / "logs/bible_audio.log"
STOP = ROOT / "logs/bible_audio.stop"
GEN = ROOT / "backend/voice_engine/generate_bible_audio.py"

for attempt in range(1, 200):
    if STOP.exists():
        break
    with LOG.open("a", encoding="utf-8") as log:
        log.write(f"SUPERVISOR start #{attempt} {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        log.flush()
        code = subprocess.call([sys.executable, "-u", str(GEN), "--apply", "--workers", "3"],
                               cwd=str(ROOT), stdout=log, stderr=subprocess.STDOUT)
        log.write(f"SUPERVISOR exit code={code} {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    if code == 0:
        break
    time.sleep(60)
