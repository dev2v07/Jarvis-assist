"""Local API endpoint configuration for the desktop client."""

from __future__ import annotations

import os

API_ROOT = os.getenv("JARVIS_API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
API_URL = f"{API_ROOT}/chat"
