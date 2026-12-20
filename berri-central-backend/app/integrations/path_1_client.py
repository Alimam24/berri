"""Path 1 – Social-emotional skills (assessment quiz and story reader).

Talks to the Path 1 service only over HTTP. Path 1's own OpenAPI file (path-1.openapi.yaml,
prepared by the Path 1 team) is the source of truth for its `input` and `result` fields;
override to_path_request() here if it needs a different wire shape.
"""
from .base_client import PathClient


class Path1Client(PathClient):
    path = "path_1"
    display_name = "Stories and skills"
