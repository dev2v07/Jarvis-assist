from pathlib import Path
import logging
import os
import sys

from dotenv import load_dotenv
from services.storage_registry import (
    StoragePaths,
    migrate_runtime_data,
    resolve_backend_root,
    resolve_data_home,
    resolve_storage_paths,
)


# =========================================================
# BASE PATHS
# =========================================================

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / "dev.env")

BACKEND_ROOT = resolve_backend_root()
DATA_HOME = resolve_data_home(BACKEND_ROOT)
FROZEN_RUNTIME = bool(getattr(sys, "frozen", False))

if FROZEN_RUNTIME:
    legacy_roots = [
        BACKEND_ROOT / "data",
        BACKEND_ROOT.parent / "data",
        Path(sys.executable).resolve().parent / "backend" / "data",
        Path(sys.executable).resolve().parent.parent / "backend" / "data",
        Path(sys.executable).resolve().parent / "data",
    ]
    migrate_runtime_data(DATA_HOME, list(dict.fromkeys(legacy_roots)))

# An explicit JARVIS_DATA_HOME (isolated test profile, portable data) must
# keep *all* mutable files together.  Previously a source run with the
# override still wrote uploads/logs/workspace/backups into the developer's
# backend folder, mixing test and user data.
DATA_HOME_OVERRIDDEN = bool(str(os.getenv("JARVIS_DATA_HOME", "") or "").strip())
_DATA_HOME_LAYOUT = FROZEN_RUNTIME or DATA_HOME_OVERRIDDEN

WORKSPACE_DIR = DATA_HOME / "workspace" if _DATA_HOME_LAYOUT else BASE_DIR / "workspace"
LOG_DIR = DATA_HOME / "logs" if _DATA_HOME_LAYOUT else BASE_DIR / "logs"
DATA_DIR = DATA_HOME
UPLOAD_DIR = DATA_HOME / "uploads" if _DATA_HOME_LAYOUT else BASE_DIR / "uploads"

FACTS_PATH = DATA_DIR / "facts"
CHROMA_PATH = DATA_DIR / "chroma"

# =========================================================
# BACKUP SETTINGS
# =========================================================

BACKUP_ROOT = DATA_HOME / "backups" if _DATA_HOME_LAYOUT else BASE_DIR / "backups"

# как часто делать backup (часы)
BACKUP_SCHEDULE_HOURS = 6

# =========================================================
# LLM SETTINGS
# =========================================================

# Default local model for a fresh install: the light model bundled with the
# Lite installer (8 GB RAM / RX 570 class PCs).  An existing installation
# keeps its own HEL_OLLAMA_MODEL from the runtime config.
OLLAMA_MODEL = "qwen3:4b"

# =========================================================
# LLM RETRY / CACHE
# =========================================================

RETRY_BACKOFF_SECONDS = 2
SEARCH_CACHE_TTL = 300

# =========================================================
# NETWORK SETTINGS
# =========================================================

NETWORK_MAX_RETRIES = 3
NETWORK_REQUEST_TIMEOUT = 10

# =========================================================
# SECURITY / POLICY SETTINGS
# =========================================================

# разрешённые домены для сетевых запросов
SAFE_NETWORK_DOMAINS = [
    "google.com",
    "youtube.com",
    "github.com",
    "stackoverflow.com",
    "wikipedia.org",
]

# запрещённые системные пути Windows
WINDOWS_SYSTEM_PATHS = [
    "C:\\Windows",
    "C:\\Program Files",
    "C:\\Program Files (x86)",
]

# =========================================================
# DIRECTORY INITIALIZATION
# =========================================================

REQUIRED_DIRS = [
    WORKSPACE_DIR,
    LOG_DIR,
    DATA_DIR,
    UPLOAD_DIR,
    FACTS_PATH,
    CHROMA_PATH,
    BACKUP_ROOT,
]

for directory in REQUIRED_DIRS:
    directory.mkdir(parents=True, exist_ok=True)

# =========================================================
# VOICE ASSISTANT SETTINGS
# =========================================================

# ---------------------------------------------
# Основные параметры ассистента
# ---------------------------------------------

VA_NAME = "Jarvis"
VA_VER = "2.0"

# ---------------------------------------------
# Wake words
# ---------------------------------------------

WAKE_WORDS = [
    "jarvis",
    "джарвис",
    "жарвис",
    "дарвис",
    "зарвис",
    "дарвец",
    "джар из",
    "зарбис",
    "нарвес",
    "диарвис",
    "завис",
    "зарес",
    "червис",
    "жаркость",
    "джар!",
    "джервис",
    "джервис!",
    "джармис!",
    "дервис!",
    "дервис",
    "здравия желаю",
    "джарлис, привет!",
    "джарлис",
    "джаррис",
    "джарбис",
    "джарбиус!",
    "джарбис",
    "джарбис!",
    "джармис"
]

# ---------------------------------------------
# Слова-паразиты команды
# ---------------------------------------------

VA_TBR = (
    "скажи",
    "покажи",
    "ответь",
    "произнеси",
    "расскажи",
    "сколько",
    "слушай"
)

# ---------------------------------------------
# микрофон
# ---------------------------------------------

MICROPHONE_INDEX = None

# ---------------------------------------------
# Chrome
# ---------------------------------------------

CHROME_PATH = r"C:\Program Files\Google\Chrome\Application\chrome.exe %s"

# ---------------------------------------------
# OpenAI
# ---------------------------------------------

OPENAI_TOKEN = os.getenv("OPENAI_TOKEN")

if not OPENAI_TOKEN:
    print("WARNING: OPENAI_TOKEN не найден в dev.env")

# =========================================================
# UNIFIED RUNTIME CONFIGURATION
# =========================================================
# Этот блок является совместимым контрактом для services/config_service.py,
# state_store.py и будущих desktop/web/mobile клиентов.

API_PORT = int(os.getenv("JARVIS_API_PORT", "8000"))

OLLAMA_BASE_URL = os.getenv(
    "HEL_OLLAMA_BASE_URL",
    "http://127.0.0.1:11434",
)

OPENAI_API_KEY = os.getenv("HEL_OPENAI_API_KEY", "") or OPENAI_TOKEN or ""
OPENAI_BASE_URL = os.getenv(
    "HEL_OPENAI_BASE_URL",
    "https://api.openai.com/v1",
)
OPENAI_MODEL = os.getenv("HEL_OPENAI_MODEL", "gpt-4o-mini")

LLM_PROVIDER = os.getenv("HEL_LLM_PROVIDER", "ollama").lower()
LLM_REQUEST_TIMEOUT = int(os.getenv("HEL_LLM_REQUEST_TIMEOUT", "45"))
LLM_MAX_RETRIES = int(os.getenv("HEL_LLM_MAX_RETRIES", "2"))

# The project environment contains both PyTorch/Silero and CTranslate2. On
# this Windows installation their OpenMP runtimes can abort the whole Python
# process when faster-whisper is loaded after the VAD stack. Keep the stable
# Vosk route as the production default; faster-whisper remains an explicit,
# diagnosable opt-in for an environment where that native conflict is solved.
STT_ENGINE = os.getenv("JARVIS_STT_ENGINE", "vosk-silero").strip().lower()

def resolve_config_home() -> Path:
    """Return one predictable, user-writable runtime-config directory.

    Source runs keep ``backend/config``.  Frozen runs must not write inside
    ``_internal`` (a PyInstaller ``--clean`` rebuild replaces it), so they use
    ``%LOCALAPPDATA%\\Jarvis Assistant\\config`` unless JARVIS_CONFIG_HOME is
    explicitly provided.
    """
    override = str(os.getenv("JARVIS_CONFIG_HOME", "") or "").strip()
    if override:
        return Path(override).expanduser()
    if getattr(sys, "frozen", False):
        local_appdata = str(os.getenv("LOCALAPPDATA", "") or "").strip()
        base = Path(local_appdata) if local_appdata else Path.home() / "AppData" / "Local"
        return base / "Jarvis Assistant" / "config"
    return BASE_DIR / "config"


CONFIG_HOME = resolve_config_home()
CONFIG_HOME.mkdir(parents=True, exist_ok=True)

STATE_DB_PATH = Path(
    os.getenv("JARVIS_STATE_DB_PATH", str(DATA_DIR / "jarvis_state.sqlite3"))
).expanduser()
STORAGE_PATHS = resolve_storage_paths(BACKEND_ROOT)
REQUEST_HISTORY_LIMIT = int(os.getenv("JARVIS_REQUEST_HISTORY_LIMIT", "100"))


def _runtime_env_path() -> Path:
    return CONFIG_HOME / ".env"


def _read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _write_env_file(path: Path, values: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# Jarvis runtime configuration"]
    lines.extend(f"{key}={value}" for key, value in sorted(values.items()))
    lines.append("")
    temporary = path.with_suffix(".tmp")
    temporary.write_text("\n".join(lines), encoding="utf-8")
    temporary.replace(path)


def _legacy_config_candidates() -> list[Path]:
    candidates = [BASE_DIR / "config" / ".env", BASE_DIR.parent / "backend" / "config" / ".env"]
    if getattr(sys, "frozen", False):
        executable = Path(sys.executable).resolve()
        # Development/acceptance runs from a checkout keep the source config
        # two levels above dist/JarvisAssistant.  Installed builds simply skip
        # this candidate when it does not exist.
        for parent in executable.parents:
            candidates.append(parent / "backend" / "config" / ".env")
    unique: list[Path] = []
    for candidate in candidates:
        if candidate not in unique:
            unique.append(candidate)
    return unique


def _migrate_legacy_runtime_config() -> None:
    """Merge legacy configs into the stable location without overwriting values."""
    target = _runtime_env_path()
    existing = _read_env_file(target)
    merged = dict(existing)
    changed = False
    for candidate in _legacy_config_candidates():
        if candidate == target or not candidate.is_file():
            continue
        for key, value in _read_env_file(candidate).items():
            current = str(merged.get(key) or "")
            # An explicit model from a newer source config wins over the stale
            # frozen default "AUTO"; all other non-empty values remain intact.
            if value and (
                not current
                or (key.endswith("_MODEL") and current.upper() == "AUTO" and value.upper() != "AUTO")
            ):
                merged[key] = value
                changed = True
    if merged and (changed or not target.is_file()):
        try:
            _write_env_file(target, merged)
            logger = logging.getLogger("jarvis.config")
            logger.info("runtime config migrated to %s (keys=%d)", target, len(merged))
        except OSError:
            logging.getLogger("jarvis.config").exception("runtime config migration failed")


# An explicit JARVIS_CONFIG_HOME is an isolated profile (tests, acceptance
# runs): it must not silently import the developer's real provider keys
# from backend/config/.env.
if not str(os.getenv("JARVIS_CONFIG_HOME", "") or "").strip():
    _migrate_legacy_runtime_config()


def read_runtime_config(mask_secrets: bool = True) -> dict[str, str]:
    """Read user runtime settings without exposing secrets in logs/UI."""

    path = _runtime_env_path()
    values: dict[str, str] = {}

    if path.exists():
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")

    if mask_secrets:
        for key in list(values):
            if "KEY" in key or "TOKEN" in key or "SECRET" in key:
                values[key] = "***" if values[key] else ""

    return values


def update_runtime_config(updates: dict[str, str]) -> None:
    """Persist runtime settings and update this process immediately."""

    path = _runtime_env_path()
    current = read_runtime_config(mask_secrets=False)
    current.update({str(k): str(v) for k, v in updates.items()})

    lines = [
        "# Jarvis runtime configuration",
        *[f"{key}={value}" for key, value in sorted(current.items())],
        "",
    ]

    temp_path = path.with_suffix(".tmp")
    temp_path.write_text("\n".join(lines), encoding="utf-8")
    temp_path.replace(path)

    for key, value in updates.items():
        os.environ[str(key)] = str(value)
