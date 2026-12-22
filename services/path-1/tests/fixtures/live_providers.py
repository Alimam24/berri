"""Test-only factory for the real Path 1 container with synthetic provider responses."""
from io import BytesIO
from math import pi, sin
import os
from pathlib import Path
import struct
from time import sleep
import wave

from app.core.config import runtime_settings
from app.integrations.providers import Providers
from app.main import create_app
from app.modules.assessments.scoring import Result
from app.modules.audio.service import decode
from app.modules.stories.activities import Story


class ControlledProviders:
    def __init__(self, real_models):
        self.generator = Providers(runtime_settings()) if real_models else None
        self.generation_attempts = {}

    def grade(self, quiz, number, answer, story=None, component=None):
        marker = Path(os.environ["PATH1_DATABASE"]).with_name(f"provider-started-{quiz['child']}")
        if answer == "Delayed practice answer" and not marker.exists():
            marker.touch()
            sleep(90)  # The acceptance test restarts the container while this job is in flight.
        if story and not self.generator:
            sleep(2)
        return Result("SCORED", 2 if story else 0)

    def generate(self, state, offset):
        if self.generator:
            return self.generator.generate(state, offset)
        count = self.generation_attempts.get(state.learner, 0)
        self.generation_attempts[state.learner] = count + 1
        if state.skill == "SK1" and count < 2:
            raise RuntimeError("Synthetic terminal generation failure.")
        return Story(
            state.pending, "Rami and Noor had different ideas for a drawing.",
            "How could Noor find out why Rami had a different idea?", "controlled", "test", 1, 1, "test",
        )


class ControlledAudio:
    def listen(self, text):
        output = BytesIO()
        with wave.open(output, "wb") as wav:
            wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            wav.writeframes(b"".join(struct.pack("<h", int(5000 * sin(2 * pi * i * 440 / 16000)))
                                     for i in range(8000)))
        return output.getvalue()

    def transcribe(self, data):
        decode(data)
        return {"text": "I can ask what they think."}


def factory():
    real_models = os.getenv("PATH1_TEST_REAL_MODELS") == "1"
    return create_app(providers=ControlledProviders(real_models), audio=None if real_models else ControlledAudio())
