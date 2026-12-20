"""Settings read from environment variables (all optional)."""
import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("BERRI_DATA_DIR", BACKEND_DIR / "data"))
DB_PATH = Path(os.environ.get("BERRI_DB", BACKEND_DIR / "berri.db"))

# Which AI provider to use. Only "mock" exists for now.
# To add a real one, see app/ai/factory.py.
TEXT_PROVIDER = os.environ.get("BERRI_TEXT_PROVIDER", "mock")      # Path 1: answer evaluation
STORY_PROVIDER = os.environ.get("BERRI_STORY_PROVIDER", "mock")    # Path 1: story generation
DRAWING_PROVIDER = os.environ.get("BERRI_DRAWING_PROVIDER", "mock")  # Path 2: drawing evaluation

# For testing the app: force every drawing to get one outcome
# (correct, partially_correct, ineffective, incorrect). Empty = normal mock.
MOCK_DRAWING_OUTCOME = os.environ.get("BERRI_MOCK_DRAWING_OUTCOME", "").strip()

# Path 2 tuning values (from the design: "team tuning values")
BLANK_MIN_INK = float(os.environ.get("BERRI_BLANK_MIN_INK", "40"))  # total line length in picture units
PROMOTE_CONTINUE_AFTER_TRIES = int(os.environ.get("BERRI_PROMOTE_AFTER", "3"))
