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

function directionalSquare(x, y, effect, scale) {
  const radians = effect.direction_deg * Math.PI / 180;
  const dx = x + .5 - effect.x, dy = y + .5 - effect.y;
  const forward = dx * Math.cos(radians) + dy * Math.sin(radians);
  const lateral = dy * Math.cos(radians) - dx * Math.sin(radians);
  return forward > 1e-9 && (effect.shape === "line"
    ? lateral >= -.5 - 1e-9 && lateral < .5 - 1e-9 && forward * scale <= effect.radius_ft + 1e-9
    : Math.abs(lateral) <= forward + 1e-9 && Math.hypot(dx, dy) * scale <= effect.radius_ft + 1e-9);
}

// Count to the far edge of the closest square with positive footprint overlap.
function farEdgeDistance(origin, center, size) {
  const first = Math.floor(center - size / 2 + 1e-9);
  const last = Math.ceil(center + size / 2 - 1e-9) - 1;
  return Math.max(1, first + 1 - origin, origin - last);
}

export function touchesBurst(token, effect, feetPerSquare) {
  if (effect.shape) {
    const firstX = Math.floor(token.x - token.footprint.w / 2 + 1e-9);
    const firstY = Math.floor(token.y - token.footprint.h / 2 + 1e-9);
    const endX = Math.ceil(token.x + token.footprint.w / 2 - 1e-9);
    const endY = Math.ceil(token.y + token.footprint.h / 2 - 1e-9);
    for (let y = firstY; y < endY; y++) {
      const row = directionalRow(y, effect, feetPerSquare, firstX, endX - 1);
      if (row) return true;
    }
    return false;
  }
  const dx = farEdgeDistance(effect.x, token.x, token.footprint.w);
  const dy = farEdgeDistance(effect.y, token.y, token.footprint.h);
  if (effect.center_z_ft !== undefined) {
    const elevation = verticalGap(token.absolute_z_ft ?? 0, tokenHeight(token, feetPerSquare), effect.center_z_ft, 0);
    return spatialDistance(dx, dy, elevation, feetPerSquare) <= effect.radius_ft + 1e-9;
  }
  return includesSquare(dx, dy, effect, feetPerSquare);
}

function directionalRow(y, effect, scale, left, right) {
  // At a fixed y both templates have one continuous horizontal interval.
  const dy = y + .5 - effect.y;
  const angle = effect.direction_deg * Math.PI / 180;
  const cos = Math.cos(angle), sin = Math.sin(angle);
  const radius = effect.radius_ft / scale;
  let low = left + .5 - effect.x, high = right + .5 - effect.x;
  const constraints = effect.shape === "line"
    ? [[cos, radius - dy * sin], [sin, .5 + dy * cos], [-sin, .5 - 2e-9 - dy * cos]]
    : [[-sin - cos, dy * (sin - cos)], [sin - cos, dy * (sin + cos)]];
  constraints.push([-cos, dy * sin]);
  for (const [slope, bound] of constraints) {
    if (Math.abs(slope) < 1e-12) {
      if (bound < -1e-9) return null;
    } else if (slope > 0) high = Math.min(high, bound / slope);
    else low = Math.max(low, bound / slope);
  }
  if (effect.shape === "cone") {
    if (Math.abs(dy) > radius) return null;
    const extent = Math.sqrt((radius - Math.abs(dy)) * (radius + Math.abs(dy)));
    low = Math.max(low, -extent);
    high = Math.min(high, extent);
  }
  left = Math.ceil(effect.x + low - .5 - 1e-9);
  right = Math.floor(effect.x + high - .5 + 1e-9);
  if (left <= right && !directionalSquare(left, y, effect, scale)) left++;
  if (left <= right && !directionalSquare(right, y, effect, scale)) right--;
  return left <= right ? {y, left, right} : null;
}

export function* burstRows(effect, arena, firstVisibleRow = 0, lastVisibleRow = arena.height_squares - 1) {
  const scale = arena.feet_per_square;
  const limit = Math.ceil(effect.radius_ft / scale) + (effect.shape === "line" ? 1 : 0);
  const first = Math.max(0, firstVisibleRow, effect.y - limit);
  const last = Math.min(arena.height_squares - 1, lastVisibleRow, effect.y + limit - 1);
  for (let y = first; y <= last; y++) {
    if (effect.shape) {
      const row = directionalRow(y, effect, scale, 0, arena.width_squares - 1);
      if (row) yield row;
      continue;
    }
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
