"""Path 3 – name and function still open (Addendum 01, section 11, item 1).

Wired up like the other Paths so it can be deployed independently once it exists.
"""
from .base_client import PathClient


class Path3Client(PathClient):
    path = "path_3"
    display_name = "Path 3"
