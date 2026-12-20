"""Read-only, session-independent recommendations."""

from .base_client import PathClient


class Path3Client(PathClient):
    path = "path_3"
    display_name = "Personalized recommendations"
