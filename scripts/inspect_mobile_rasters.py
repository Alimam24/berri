"""Check the actual queued Path 2 PNGs captured by the mobile integration test."""

import hashlib
import io
import json
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw



ROOT = Path(__file__).resolve().parents[1]
PATH_2 = ROOT / "services/path-2"
REPORTS = ROOT / "reports/mobile-path2"


def main():
    sys.path.insert(0, str(PATH_2))
    from drawings import clean_strokes, render_strokes

    report = json.loads((REPORTS / "live-results.json").read_text(encoding="utf-8"))
    catalogue = json.loads((PATH_2 / "contracts/path-2-challenges.json").read_text(encoding="utf-8"))
    assert len(report["rows"]) == len(catalogue["challenges"]) == 5

    results = []
    sheet = Image.new("RGB", (840, 315 * 3), "#ffffff")
    labels = ImageDraw.Draw(sheet)
    for index, (row, challenge) in enumerate(zip(report["rows"], catalogue["challenges"], strict=True)):
        challenge_id = row["challenge"]
        assert row["capturedQueuedPng"]
        assert challenge_id == row["scene"] == challenge["scene"]
        assert row["centralId"] == challenge["central_id"]
        asset = challenge["asset_key"]
        scene_file = PATH_2 / "scenes" / asset
        mobile_file = ROOT / "mobile/assets/worksheets" / asset
        assert mobile_file.read_bytes() == scene_file.read_bytes()
        file = REPORTS / f"{challenge_id}.png"

        expected_png = render_strokes(scene_file, clean_strokes(row["strokes"]))
        with Image.open(file) as actual, Image.open(io.BytesIO(expected_png)) as expected, Image.open(mobile_file) as blank:
            assert (actual.format, actual.mode, actual.size) == ("PNG", "RGB", (800, 600))
            assert ImageChops.difference(actual, expected).getbbox() is None
            bounds = ImageChops.difference(actual, blank.convert("RGB")).getbbox()
            assert bounds
            x, y = row["strokes"][0][0]
            assert actual.getpixel((int(x * 2), int(y * 2))) == (0, 0, 0)
            left, top = 420 * (index % 2), 315 * (index // 2)
            labels.text((left + 10, top + 6), challenge_id, fill="#111111")
            sheet.paste(actual.resize((400, 300), Image.Resampling.LANCZOS), (left + 10, top + 15))
        results.append({"challenge": challenge_id, "pixel_match": True, "changed_bounds": bounds,
                        "sha256": hashlib.sha256(file.read_bytes()).hexdigest()})
    sheet.save(REPORTS / "queued-pngs.png")
    (REPORTS / "raster-checks.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print("Verified five actual 800 x 600 RGB PNGs and byte-identical mobile worksheets.")


if __name__ == "__main__":
    main()
