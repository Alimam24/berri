import io
import math
from pathlib import Path

from PIL import Image, ImageDraw, UnidentifiedImageError


MAX_POINTS = 30_000
WIDTH, HEIGHT = 400, 300


class DrawingError(ValueError):
    def __init__(self, message, code="bad_strokes"):
        super().__init__(message)
        self.code = code


def inspect_image(data: bytes) -> Image.Image:
    try:
        with Image.open(io.BytesIO(data), formats=("PNG", "JPEG")) as image:
            if image.width * image.height > 12_000_000 or getattr(image, "n_frames", 1) != 1:
                raise DrawingError("Expected a single PNG or JPEG of at most 12 megapixels.")
            return image.convert("RGB")
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as error:
        raise DrawingError("The image must be a valid PNG or JPEG.") from error


def clean_strokes(strokes) -> list:
    if not isinstance(strokes, list) or len(strokes) > 600:
        raise DrawingError("Invalid stroke list.")
    cleaned, count = [], 0
    for line in strokes:
        if not isinstance(line, list):
            raise DrawingError("Invalid stroke.")
        count += len(line)
        if count > MAX_POINTS:
            raise DrawingError("Too many drawing points.", "too_many_points")
        points = []
        for point in line:
            if not isinstance(point, (list, tuple)) or len(point) != 2:
                raise DrawingError("Each drawing point must contain x and y coordinates.")
            if any(type(value) not in (int, float) or abs(value) > 10_000 or not math.isfinite(value)
                   for value in point):
                raise DrawingError("Invalid drawing coordinate.")
            points.append([round(max(-60, min(point[0], WIDTH + 60)), 1),
                           round(max(-60, min(point[1], HEIGHT + 60)), 1)])
        if points:
            cleaned.append(points)
    return cleaned


def ink_length(strokes):
    return sum(2 if len(line) == 1 else sum(math.dist(a, b) for a, b in zip(line, line[1:]))
               for line in strokes)


def render_strokes(scene: Path, strokes: list) -> bytes:
    with inspect_image(scene.read_bytes()) as background:
        image = background.resize((WIDTH * 2, HEIGHT * 2), Image.Resampling.LANCZOS)
    with image:
        ink = ImageDraw.Draw(image)
        for line in strokes:
            points = [(x * 2, y * 2) for x, y in line]
            if len(points) > 1:
                ink.line(points, fill="black", width=8, joint="curve")
            for x, y in (points[0], points[-1]):
                ink.ellipse((x - 4, y - 4, x + 3, y + 3), fill="black")
        output = io.BytesIO()
        image.save(output, format="PNG")
    return output.getvalue()
