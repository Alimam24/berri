"""Selects the right Path client. Built once at startup, closed at shutdown."""

import httpx
from pydantic import HttpUrl

from ..core.config import PATH_NAMES, Settings
from ..core.exceptions import InvalidRequest
from ..modules.recommendations.service import load_registry
from .base_client import PathClient
from .path_1_client import Path1Client
from .path_2_client import Path2Client
from .path_3_client import Path3Client

CLIENT_CLASSES: dict[str, type[PathClient]] = {"path_1": Path1Client, "path_2": Path2Client, "path_3": Path3Client}


def require_activity(path):
    if path not in ("path_1", "path_2"):
        raise InvalidRequest("Use the dedicated recommendations endpoint.")


class PathRegistry:
    def __init__(self, settings: Settings, transports: dict[str, httpx.AsyncBaseTransport] | None = None):
        self.settings = settings
        self.skills = load_registry(settings)
        tokens = set()
        for path in PATH_NAMES:
            url = settings.path_base_url(path)
            if not url:
                continue
            parsed = HttpUrl(url)
            if parsed.username or parsed.password or parsed.query or parsed.fragment:
                raise ValueError("Invalid service URL")
            if settings.environment == "production":
                token = settings.path_service_token(path)
                if (
                    token == settings.jwt_secret.get_secret_value()
                    or len(token) < 32
                    or len(set(token)) < 12
                    or token in tokens
                    or "change-me" in token.lower()
                ):
                    raise RuntimeError("Configure distinct strong Path credentials")
                tokens.add(token)
        transports = transports or {}
        self.clients: dict[str, PathClient] = {
            name: CLIENT_CLASSES[name](settings, transport=transports.get(name)) for name in PATH_NAMES
        }

    def get(self, path: str) -> PathClient:
        client = self.clients.get(path)
        if client is None:
            raise InvalidRequest(f"Unknown path: {path}")
        return client

    async def aclose(self) -> None:
        for client in self.clients.values():
            await client.aclose()
