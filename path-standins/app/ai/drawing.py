"""Path 2 drawing evaluation. Only a mock evaluator for now.

The real one (computer vision) will receive the same strokes. Strokes are lists of
[x, y] points in picture coordinates (the picture is 400 x 300), so they can be
drawn into an image on the server with any drawing library.
"""
import math

from .. import config

OUTCOMES = ("correct", "partially_correct", "ineffective", "incorrect")
PICTURE_W, PICTURE_H = 400, 300


def ink_length(strokes: list) -> float:
    total = 0.0
    for stroke in strokes:
        for (x1, y1), (x2, y2) in zip(stroke, stroke[1:]):
            total += math.hypot(x2 - x1, y2 - y1)
        if len(stroke) == 1:
            total += 2  # a dot still counts a little
    return total


def is_nearly_blank(strokes: list) -> bool:
    return ink_length(strokes) < config.BLANK_MIN_INK


class DrawingEvaluator:
    name = "base"

    def evaluate(self, challenge: dict, strokes: list) -> str:  # pragma: no cover
        raise NotImplementedError


class MockDrawingEvaluator(DrawingEvaluator):
    """Decides ONLY by how much was drawn. Meaningless; for testing the flow."""

    name = "mock"

    def evaluate(self, challenge, strokes):
        if config.MOCK_DRAWING_OUTCOME in OUTCOMES:
            return config.MOCK_DRAWING_OUTCOME
        ink = ink_length(strokes)
        if ink >= 600:
            return "correct"
        if ink >= 300:
            return "partially_correct"
        if ink >= 120:
            return "ineffective"
        return "incorrect"
