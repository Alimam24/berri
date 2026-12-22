"""Path 2 – Creative problem solving (drawing challenges).

Talks to the Path 2 service only over HTTP. Drawings travel as file references (signed URLs)
or stroke data inside `input`, as Path 2's OpenAPI file defines.
"""
from .base_client import PathClient


class Path2Client(PathClient):
    path = "path_2"
    display_name = "Problem solving"
