"""Regenerate the Path 1 OpenAPI snapshot without loading local credentials."""
import os
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch

import yaml

from app.core.config import SERVICE_ROOT
from app.main import create_app


def export():
    with TemporaryDirectory() as temp, patch.dict(
        os.environ, BERRI_SERVICE_TOKEN="schema-only", PATH1_DATABASE=str(Path(temp) / "export.db")
    ):
        schema = create_app().openapi()
    schema["x-central-contract-version"] = "1.0.0"
    schema["x-path-1-scope"] = {
        "queries": ["skills", "overview", "assessment", "report", "stories", "story"],
        "actions": ["start_assessment", "save_answer", "submit_assessment", "new_story",
                    "story_progress", "story_answer"],
        "audio": ["listen", "transcribe"],
    }
    return schema


if __name__ == "__main__":
    (SERVICE_ROOT / "contracts/path-1.openapi.yaml").write_text(
        yaml.safe_dump(export(), sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
