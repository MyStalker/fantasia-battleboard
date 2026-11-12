import {measurePath, movementSquares} from "./ruler.js";

export const DEFAULT_REACH_FT = 5;

export function tokenSquares(token, arena) {
  const width = Math.ceil(token.footprint.w), height = Math.ceil(token.footprint.h);
  const left = Math.max(0, Math.min(arena.width_squares - width, Math.round(token.x - width / 2)));
  const top = Math.max(0, Math.min(arena.height_squares - height, Math.round(token.y - height / 2)));
  return {left, right: left + width - 1, top, bottom: top + height - 1};
}

function nearestAxis(firstStart, firstEnd, secondStart, secondEnd) {
  if (firstEnd < secondStart) return [firstEnd, secondStart];
  if (secondEnd < firstStart) return [firstStart, secondEnd];
  const shared = Math.max(firstStart, secondStart);
  return [shared, shared];
}

function spatialDistance(dx, dy, elevation, scale) {
  const verticalSquares = Math.abs(elevation) / scale;
  const whole = Math.floor(verticalSquares);
  const fraction = verticalSquares - whole;

  // A step along two or three axes is one diagonal under the Battleboard grid rule.
  const gridCost = (dz) => {
    const [longest, middle] = [dx, dy, dz].sort((a, b) => b - a);
    return movementSquares(longest - middle, middle);
  };
  const lower = gridCost(whole);
  if (fraction === 0) return lower * scale;
  return (lower + fraction * (gridCost(whole + 1) - lower)) * scale;
}

export function measureRange(source, target, arena) {
  const from = tokenSquares(source, arena), to = tokenSquares(target, arena);
  const [fromX, toX] = nearestAxis(from.left, from.right, to.left, to.right);
  const [fromY, toY] = nearestAxis(from.top, from.bottom, to.top, to.bottom);
  const scale = arena.feet_per_square;
  const horizontal = measurePath([{x: fromX + .5, y: fromY + .5}, {x: toX + .5, y: toY + .5}], scale);
  const elevationFeet = (target.absolute_z_ft ?? 0) - (source.absolute_z_ft ?? 0);
  return {...horizontal, elevationFeet,
    spatialFeet: spatialDistance(Math.abs(toX - fromX), Math.abs(toY - fromY), elevationFeet, scale)};
}

function withinReach(dx, dy, elevationFeet, distanceFeet, reachFeet, feetPerSquare) {
  // Keep the planar second-diagonal exception for natural melee reach.
  return distanceFeet <= reachFeet + 1e-9 ||
    (elevationFeet === 0 && feetPerSquare === 5 && reachFeet >= 10 && dx === 2 && dy === 2);
}

export function rangeIsWithinReach(source, measurement, arena) {
  const {from, to} = measurement.segments[0];
  return withinReach(Math.abs(to.x - from.x), Math.abs(to.y - from.y),
    measurement.elevationFeet, measurement.spatialFeet, source.reach_ft ?? DEFAULT_REACH_FT, arena.feet_per_square);
}

export function* reachRows(token, arena, firstVisibleRow = 0, lastVisibleRow = arena.height_squares - 1, elevationFeet = 0) {
  const footprint = tokenSquares(token, arena);
  const reachFeet = token.reach_ft ?? DEFAULT_REACH_FT;
  const feetPerSquare = arena.feet_per_square;
  const canReach = (dx, dy) => withinReach(dx, dy, elevationFeet,
    spatialDistance(dx, dy, elevationFeet, feetPerSquare), reachFeet, feetPerSquare);
  if (!canReach(0, 0)) return;
  const limit = Math.ceil(reachFeet / feetPerSquare);
  const first = Math.max(0, firstVisibleRow, footprint.top - limit);
  const last = Math.min(arena.height_squares - 1, lastVisibleRow, footprint.bottom + limit);
  for (let y = first; y <= last; y++) {
    const dy = Math.max(0, footprint.top - y, y - footprint.bottom);
    if (!canReach(0, dy)) continue;
    let low = 0, high = Math.min(limit, arena.width_squares - 1);
    while (low < high) {
      const middle = Math.ceil((low + high) / 2);
      if (canReach(middle, dy)) low = middle;
      else high = middle - 1;
    }
    const left = Math.max(0, footprint.left - low);
    const right = Math.min(arena.width_squares - 1, footprint.right + low);
    if (dy > 0 || elevationFeet !== 0 || reachFeet === 0) {
      yield {y, left, right};
    } else {
      if (left < footprint.left) yield {y, left, right: footprint.left - 1};
      if (right > footprint.right) yield {y, left: footprint.right + 1, right};
    }
  }
}

export function drawReach(ctx, token, arena, view, elevationFeet) {
  const firstRow = Math.floor(-view.top / view.unit);
  const lastRow = Math.floor((view.height - view.top) / view.unit);
  ctx.fillStyle = "#8ce2c34d";
  for (const {y, left, right} of reachRows(token, arena, firstRow, lastRow, elevationFeet)) {
    ctx.fillRect(view.left + left * view.unit, view.top + y * view.unit, (right - left + 1) * view.unit, view.unit);
  }
}
