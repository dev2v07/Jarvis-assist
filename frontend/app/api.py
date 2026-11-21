"""Local API endpoint configuration for the desktop client."""

from __future__ import annotations

import os

API_ROOT = os.getenv("JARVIS_API_BASE_URL", f"http://127.0.0.1:{os.getenv('JARVIS_API_PORT', '8000')}").rstrip("/")
API_URL = f"{API_ROOT}/chat"
