// Drawing data helpers. A stroke is a list of [x, y] points in PICTURE coordinates
// (the picture is always 400 × 300), so rotating the device or changing the screen size
// never moves a line off its spot in the scene.

export const PICTURE_W = 400;
export const PICTURE_H = 300;
export const PEN_WIDTH = 4; // fixed line width, in picture units
export const HALO_WIDTH = 9; // white edge around the lines, on screen only: never saved or sent
export const ERASER_RADIUS = 14;
export const BLANK_MIN_INK = 40; // must match BERRI_BLANK_MIN_INK on the server (team tuning value)

export function pathFromPoints(points) {
  if (!points.length) return '';
  let d = `M ${points[0][0]} ${points[0][1]}`;
  for (let i = 1; i < points.length; i += 1) d += ` L ${points[i][0]} ${points[i][1]}`;
  return d;
}

export function inkLength(strokes) {
  let total = 0;
  for (const s of strokes) {
    for (let i = 1; i < s.length; i += 1) total += Math.hypot(s[i][0] - s[i - 1][0], s[i][1] - s[i - 1][1]);
    if (s.length === 1) total += 2;
  }
  return total;
}

export const isNearlyBlank = (strokes) => inkLength(strokes) < BLANK_MIN_INK;

// Adds points in between so the eraser catches lines drawn quickly (points far apart).
function densify(stroke, step = 4) {
  const out = [stroke[0]];
  for (let i = 1; i < stroke.length; i += 1) {
    const [x1, y1] = stroke[i - 1];
    const [x2, y2] = stroke[i];
    const n = Math.floor(Math.hypot(x2 - x1, y2 - y1) / step);
    for (let k = 1; k <= n; k += 1) out.push([x1 + ((x2 - x1) * k) / (n + 1), y1 + ((y2 - y1) * k) / (n + 1)]);
    out.push(stroke[i]);
  }
  return out;
}

// Erases the parts of the child's lines that are under the eraser circle.
// The challenge picture is a separate layer, so it can never be erased.
// Returns the same array if nothing changed.
export function eraseAt(strokes, x, y, radius = ERASER_RADIUS) {
  const r2 = radius * radius;
  let changed = false;
  const result = [];
  for (const stroke of strokes) {
    const near = stroke.some(([px, py]) => (px - x) ** 2 + (py - y) ** 2 <= r2 * 4);
    if (!near) {
      result.push(stroke);
      continue;
    }
    const dense = stroke.length > 1 ? densify(stroke) : stroke;
    const pieces = [];
    let piece = [];
    let cut = false;
    for (const p of dense) {
      if ((p[0] - x) ** 2 + (p[1] - y) ** 2 <= r2) {
        cut = true;
        if (piece.length) pieces.push(piece);
        piece = [];
      } else {
        piece.push(p);
      }
    }
    if (piece.length) pieces.push(piece);
    if (cut) {
      changed = true;
      result.push(...pieces.map((pc) => pc.map(([px, py]) => [round1(px), round1(py)])));
    } else {
      result.push(stroke); // nothing erased: keep the original stroke
    }
  }
  return changed ? result : strokes;
}

export const round1 = (v) => Math.round(v * 10) / 10;

export function toPicturePoint(x, y, viewportWidth) {
  const scale = viewportWidth / PICTURE_W;
  return [round1(Math.min(PICTURE_W, Math.max(0, x / scale))),
    round1(Math.min(PICTURE_H, Math.max(0, y / scale)))];
}
