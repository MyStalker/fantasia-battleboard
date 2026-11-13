import {drawMeasurementLabel, formatDistance, movementSquares, spatialDistance} from "./ruler.js";
import {tokenHeight, verticalGap} from "./reach.js";

export function burstOrigin(point, view) {
  const x = (point.x - view.left) / view.unit;
  const y = (point.y - view.top) / view.unit;
  if (x < 0 || x > view.columns || y < 0 || y > view.rows) return null;
  return {x: Math.round(x), y: Math.round(y)};
}

function includesSquare(dx, dy, effect, feetPerSquare) {
  const diagonal = Math.min(dx, dy);
  const straight = Math.max(dx, dy) - diagonal;
  return movementSquares(straight, diagonal) * feetPerSquare <= effect.radius_ft + 1e-9;
}

// Count to the far edge of the closest square with positive footprint overlap.
function farEdgeDistance(origin, center, size) {
  const first = Math.floor(center - size / 2 + 1e-9);
  const last = Math.ceil(center + size / 2 - 1e-9) - 1;
  return Math.max(1, first + 1 - origin, origin - last);
}

export function touchesBurst(token, effect, feetPerSquare) {
  const dx = farEdgeDistance(effect.x, token.x, token.footprint.w);
  const dy = farEdgeDistance(effect.y, token.y, token.footprint.h);
  if (effect.center_z_ft !== undefined) {
    const elevation = verticalGap(token.absolute_z_ft ?? 0, tokenHeight(token, feetPerSquare), effect.center_z_ft, 0);
    return spatialDistance(dx, dy, elevation, feetPerSquare) <= effect.radius_ft + 1e-9;
  }
  return includesSquare(dx, dy, effect, feetPerSquare);
}

export function* burstRows(effect, arena, firstVisibleRow = 0, lastVisibleRow = arena.height_squares - 1) {
  const scale = arena.feet_per_square;
  const limit = Math.ceil(effect.radius_ft / scale);
  const first = Math.max(0, firstVisibleRow, effect.y - limit);
  const last = Math.min(arena.height_squares - 1, lastVisibleRow, effect.y + limit - 1);
  for (let y = first; y <= last; y++) {
    const dy = Math.max(effect.y - y, y + 1 - effect.y);
    if (!includesSquare(1, dy, effect, scale)) continue;
    let low = 1, high = Math.min(limit, arena.width_squares);
    while (low < high) {
      const middle = Math.ceil((low + high) / 2);
      if (includesSquare(middle, dy, effect, scale)) low = middle;
      else high = middle - 1;
    }
    yield {y, left: Math.max(0, effect.x - low), right: Math.min(arena.width_squares - 1, effect.x + low - 1)};
  }
}

export function drawBurst(ctx, effect, arena, view, emphasized) {
  const {left, top, unit, height} = view;
  const first = Math.floor(-top / unit);
  const last = Math.floor((height - top) / unit);
  ctx.fillStyle = emphasized ? "#eeb56a66" : "#eeb56a44";
  for (const row of burstRows(effect, arena, first, last)) {
    ctx.fillRect(left + row.left * unit, top + row.y * unit, (row.right - row.left + 1) * unit, unit);
  }
  const x = left + effect.x * unit, y = top + effect.y * unit;
  ctx.fillStyle = "#ffd193";
  ctx.fillRect(x - 4, y - 1, 8, 2);
  ctx.fillRect(x - 1, y - 4, 2, 8);
  if (effect.center_z_ft !== undefined) {
    drawMeasurementLabel(ctx, `Sphere at ${formatDistance(effect.center_z_ft)}`, {x, y}, view);
  }
}
