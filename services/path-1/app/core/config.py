"""Runtime settings and the standalone service root."""
import os
from pathlib import Path
from typing import NamedTuple
from urllib.parse import urlsplit


from dotenv import dotenv_values

SERVICE_ROOT = Path(__file__).resolve().parents[2]


def runtime_settings():
    config = {**dotenv_values(SERVICE_ROOT / ".env", interpolate=False), **os.environ}
    token = config.get("BERRI_SERVICE_TOKEN") or ""
    if not token or not token.isascii() or any(c.isspace() for c in token):
        raise RuntimeError("Set BERRI_SERVICE_TOKEN in .env or the environment.")
    return config


class OllamaSettings(NamedTuple):
    url: str
    timeout: int


def ollama_settings(config=None) -> OllamaSettings:
    config = os.environ if config is None else config
    url = (config.get("PATH1_OLLAMA_URL") or "http://127.0.0.1:11434").rstrip("/")
    parts = urlsplit(url)
    timeout = int(config.get("PATH1_OLLAMA_TIMEOUT_SECONDS") or "180")
    if (parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None
            or parts.query or parts.fragment or parts.path or parts.port == 0
            or any(ch.isspace() for ch in url) or timeout <= 0):
        raise ValueError("Invalid Ollama settings")
    return OllamaSettings(url, timeout)


def generation_debug() -> bool:
    return os.getenv("GENERATION_DEBUG", "false").strip().lower() == "true"
