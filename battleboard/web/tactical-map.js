import {formatDistance} from "./ruler.js";
import {tokenHeight} from "./reach.js";

export function movementText(move) {
  const extra = move.difficult_extra_ft ? ` (+${formatDistance(move.difficult_extra_ft)} difficult terrain)` : "";
  return `${move.name} · ${formatDistance(move.movement_ft)} movement${extra}`;
}

// Match the committed route in tactics.py so dropping the token preserves the quoted cost.
export function dragMovement(token, position, {arena, terrain}) {
  const target = {...token, ...position};
  const x = Math.floor(token.x), y = Math.floor(token.y);
  const dx = Math.floor(target.x) - x, dy = Math.floor(target.y) - y;
  const steps = Math.max(Math.abs(dx), Math.abs(dy));
  const dz = target.absolute_z_ft - token.absolute_z_ft;
  const difficult = token.support === "air" || target.support === "air"
    ? [] : terrain.filter(region => region.tactical === "difficult");
  let lastX = x, lastY = y, diagonals = 0, distance = 0, surcharge = 0;
  for (let step = 1; step <= steps; step++) {
    const px = Math.floor(x + dx * step / steps + .5), py = Math.floor(y + dy * step / steps + .5);
    const diagonal = px !== lastX && py !== lastY;
    if (diagonal) diagonals++;
    const cost = diagonal && diagonals % 2 === 0 ? 2 : 1;
    distance += cost;
    const z = token.absolute_z_ft + dz * step / steps;
    if (difficult.some(region => {
      if (Math.abs(region.elevation_ft - z) > 1e-6) return false;
      const u = (px + .5 - region.x) / region.width, v = (py + .5 - region.y) / region.height;
      return region.shape === "circle" ? (u - .5) ** 2 + (v - .5) ** 2 <= .25
        : u >= 0 && u <= 1 && v >= 0 && v <= 1;
    })) surcharge += cost;
    lastX = px;
    lastY = py;
  }
  return {name: token.name, movement_ft: (distance + surcharge) * arena.feet_per_square + Math.abs(dz),
    difficult_extra_ft: surcharge * arena.feet_per_square};
}

export function drawTrails(ctx, moves, view, sideScale) {
  if (!moves.length) return;
  const {left, top, unit} = view;
  const last = moves.at(-1);
  const projectY = point => top + (sideScale ? (view.upper - point.absolute_z_ft) / sideScale : point.y) * unit;
  ctx.save();
  ctx.setLineDash([4, 3]);
  for (const {from, to} of moves) {
    const x = left + to.x * unit, y = projectY(to);
    const startX = left + from.x * unit, startY = projectY(from);
    if (startX === x && startY === y) continue;
    const angle = Math.atan2(y - startY, x - startX);
    ctx.strokeStyle = to === last.to ? "#9ff5d6" : "#9ff5d680";
    ctx.lineWidth = to === last.to ? 2 : 1.5;
    ctx.beginPath();
    ctx.moveTo(startX, startY);
    ctx.lineTo(x, y);
    ctx.stroke();
    ctx.fillStyle = ctx.strokeStyle;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x - 7 * Math.cos(angle - .45), y - 7 * Math.sin(angle - .45));
    ctx.lineTo(x - 7 * Math.cos(angle + .45), y - 7 * Math.sin(angle + .45));
    ctx.fill();
  }
  ctx.restore();
}

function intersectsBlocker(from, to, region) {
  const axes = [
    [from.x, to.x, region.x, region.x + region.width],
    [from.y, to.y, region.y, region.y + region.height],
    [from.z, to.z, region.elevation_ft, region.elevation_ft + (region.height_ft ?? 5)],
  ];
  let enter = 1e-8, exit = 1 - 1e-8;
  for (const [start, end, low, high] of axes) {
    const delta = end - start;
    if (delta === 0) {
      if (start < low || start > high) return false;
      continue;
    }
    const first = (low - start) / delta, second = (high - start) / delta;
    enter = Math.max(enter, Math.min(first, second));
    exit = Math.min(exit, Math.max(first, second));
    if (enter > exit) return false;
  }
  if (region.shape !== "circle") return true;
  const x = (from.x - region.x) / region.width - .5, y = (from.y - region.y) / region.height - .5;
  const dx = (to.x - from.x) / region.width, dy = (to.y - from.y) / region.height;
  const length = dx * dx + dy * dy;
  const t = length ? Math.max(enter, Math.min(exit, -(x * dx + y * dy) / length)) : enter;
  return (x + t * dx) ** 2 + (y + t * dy) ** 2 <= .25;
}

export function sightStatus(source, target, terrain, scale) {
  const blockers = terrain.filter(region => region.tactical === "wall" || region.tactical === "obstacle");
  const from = {x: source.x, y: source.y, z: source.absolute_z_ft + tokenHeight(source, scale) / 2};
  const z = target.absolute_z_ft + tokenHeight(target, scale) / 2;
  const dx = target.footprint.w / 2, dy = target.footprint.h / 2;
  const rays = [[0, 0], [-dx, -dy], [dx, -dy], [-dx, dy], [dx, dy]].map(([x, y]) => {
    const to = {x: target.x + x, y: target.y + y, z};
    return {to, blocked: blockers.some(region => intersectsBlocker(from, to, region))};
  });
  const blocked = rays.filter(ray => ray.blocked).length;
  return {from, rays, label: blocked === rays.length ? "Sight blocked" : blocked ? "Cover" : "Clear sight"};
}

export function drawSight(ctx, sight, view) {
  const {left, top, unit} = view;
  ctx.save();
  ctx.setLineDash([2, 4]);
  ctx.lineWidth = 1;
  for (const {to, blocked} of sight.rays) {
    ctx.strokeStyle = blocked ? "#ff8883" : "#9ff5d6";
    ctx.beginPath();
    ctx.moveTo(left + sight.from.x * unit, top + sight.from.y * unit);
    ctx.lineTo(left + to.x * unit, top + to.y * unit);
    ctx.stroke();
  }
  ctx.restore();
}
