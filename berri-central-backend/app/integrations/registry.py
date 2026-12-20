"""Selects the right Path client. Built once at startup, closed at shutdown."""
import httpx

from ..core.config import PATH_NAMES, Settings
from ..core.exceptions import InvalidRequest
from .base_client import PathClient
from .path_1_client import Path1Client
from .path_2_client import Path2Client
from .path_3_client import Path3Client

CLIENT_CLASSES: dict[str, type[PathClient]] = {"path_1": Path1Client, "path_2": Path2Client, "path_3": Path3Client}


class PathRegistry:
    def __init__(self, settings: Settings, transports: dict[str, httpx.AsyncBaseTransport] | None = None):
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
