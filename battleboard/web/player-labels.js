import {resourceRows, drawResourceRows, RESOURCE_ROW_HEIGHT} from "./resources.js";
import {formatDistance} from "./ruler.js";
import {badgeWidth, drawConditionBadge} from "./conditions.js";

const FONT = "10px Segoe UI, sans-serif";
const LINE_HEIGHT = 13;

function overlaps(a, b) {
  return a.x < b.x + b.w + 2 && a.x + a.w + 2 > b.x &&
    a.y < b.y + b.h + 2 && a.y + a.h + 2 > b.y;
}

export function layoutPlayerLabels(ctx, tokens, view) {
  const {left, top, unit, width, height} = view;
  const bodies = tokens.map(token => {
    const x = left + token.x * unit, y = top + token.y * unit;
    const w = Math.max(16, token.footprint.w * unit), h = Math.max(16, token.footprint.h * unit);
    return {x: x - w / 2, y: y - h / 2, w, h};
  });
  const occupied = [...bodies];
  const labels = [];
  let overflowX = 8, overflowY = height + 4, overflowHeight = 0;
  ctx.font = FONT;
  for (const [index, token] of tokens.entries()) {
    const stats = [];
    if (!token.mystaria_resources && (token.hp?.current != null || token.hp?.max != null)) stats.push(`HP ${token.hp.current ?? "-"}/${token.hp.max ?? "-"}`);
    if (token.ac != null) stats.push(`AC ${token.ac}`);
    if (token.absolute_z_ft != null && (token.absolute_z_ft !== 0 || token.support === "air")) {
      stats.push(formatDistance(token.absolute_z_ft));
    }
    const reserves = resourceRows(token);
    const hp = !token.mystaria_resources && token.hp?.current != null && token.hp.max > 0 ? token.hp : null;
    const {lost = 0, gained = 0} = token.hp_change ?? {};
    const hpDelta = token.mystaria_resources?.health_bar === false ? "" : [lost ? `−${lost} HP` : "", gained ? `+${gained} HP` : ""].filter(Boolean).join(" · ");
    const lines = [...(token.name ? [token.name] : []), ...(stats.length ? [stats.join(" · ")] : [])];
    const badgeRows = [];
    let badgeRow, badgeRowWidth = 0;
    for (const badge of token.conditions ?? []) {
      const badgeSize = badgeWidth(ctx, badge);
      if (!badgeRow || badgeRowWidth + 3 + badgeSize > width - 26) {
        badgeRow = [];
        badgeRows.push(badgeRow);
        badgeRowWidth = 0;
      }
      badgeRowWidth += (badgeRow.length ? 3 : 0) + badgeSize;
      badgeRow.push({badge, offset: badgeRowWidth - badgeSize});
    }
    if (!lines.length && !badgeRows.length && !reserves.length && !hpDelta) continue;
    const body = bodies[index], cx = body.x + body.w / 2, cy = body.y + body.h / 2;
    const w = Math.min(width - 16, Math.ceil(Math.max(
      ...lines.map(line => ctx.measureText(line).width),
      ...reserves.map(row => ctx.measureText(row.text).width+6),
      hp ? Math.max(28, Math.min(bodies[index].w, 78)) : 0, ctx.measureText(hpDelta).width,
      ...badgeRows.map(row => row.at(-1).offset + badgeWidth(ctx, row.at(-1).badge)),
    )) + 8);
    const healthHeight = reserves.length * RESOURCE_ROW_HEIGHT + (hp ? 8 : 0) + (hpDelta ? LINE_HEIGHT : 0);
    const h = lines.length * LINE_HEIGHT + badgeRows.length * 18 + healthHeight + 4;
    const centeredX = Math.max(8, Math.min(width - w - 8, cx - w / 2));
    const candidates = [
      [centeredX, body.y + body.h + 4], [centeredX, body.y - h - 4],
      [body.x + body.w + 4, cy - h / 2], [body.x - w - 4, cy - h / 2],
    ];
    for (const shift of [16, 32, 48, 64]) {
      candidates.push([centeredX, body.y + body.h + 4 + shift], [centeredX, body.y - h - 4 - shift]);
      candidates.push([centeredX - shift, body.y + body.h + 4], [centeredX + shift, body.y + body.h + 4]);
    }
    const fits = candidate =>
      candidate.x >= 8 && candidate.x + w <= width - 8 && candidate.y >= 3 &&
      candidate.y + h <= height - 3 && !occupied.some(other => overlaps(candidate, other));
    let placed = candidates.map(([x, y]) => ({x, y, w, h})).find(fits);
    if (!placed) {
      let nearest = Infinity;
      for (let y = 3; y + h <= height - 3; y += 12) {
        for (let x = 8; x + w <= width - 8; x += 12) {
          const distance = (x + w / 2 - cx) ** 2 + (y + h / 2 - cy) ** 2;
          if (distance < nearest && fits({x, y, w, h})) {
            nearest = distance;
            placed = {x, y, w, h};
          }
        }
      }
    }
    if (!placed) {
      if (overflowX + w > width - 8) {
        overflowX = 8;
        overflowY += overflowHeight + 4;
        overflowHeight = 0;
      }
      placed = {x: overflowX, y: overflowY, w, h};
      overflowX += w + 4;
      overflowHeight = Math.max(overflowHeight, h);
    }
    occupied.push(placed);
    labels.push({...placed, lines, badgeRows, body, cx, cy, hp, reserves, hpDelta, healthHeight, lost, gained,
      endHp: token.hp_change?.end_hp});
  }
  return {labels, height: overflowHeight ? overflowY + overflowHeight + 4 : height};
}

export function drawPlayerLabels(ctx, labels) {
  ctx.font = FONT;
  ctx.textAlign = "left";
  ctx.textBaseline = "middle";
  ctx.strokeStyle = "#97b2b9";
  ctx.lineWidth = 1;
  for (const {x, y, w, h, body, cx, cy} of labels) {
    const endX = Math.min(x + w, Math.max(x, cx));
    const endY = Math.min(y + h, Math.max(y, cy));
    ctx.beginPath();
    const dx = endX - cx, dy = endY - cy;
    const edge = Math.min(1, (body.w / 2) / Math.abs(dx), (body.h / 2) / Math.abs(dy));
    ctx.moveTo(cx + dx * edge, cy + dy * edge);
    ctx.lineTo(endX, endY);
    ctx.stroke();
  }
  for (const {x, y, w, h, lines, badgeRows, hp, reserves = [], hpDelta, healthHeight, lost, gained, endHp} of labels) {
    ctx.fillStyle = "#101b20";
    ctx.fillRect(x, y, w, h);
    ctx.fillStyle = "#eaf5f1";
    lines.forEach((line, index) => ctx.fillText(line, x + 4, y + 2 + LINE_HEIGHT * (index + .5), w - 8));
    let healthY = y + 2 + lines.length * LINE_HEIGHT;
    if (hp) {
      drawHealthBar(ctx, hp, x + 4, healthY + 1, w - 8, lost, gained, endHp);
      healthY += 8;
    }
    healthY = drawResourceRows(ctx,reserves,x+2,healthY,w-4);
    if (hpDelta) {
      ctx.fillStyle = lost && gained ? "#eaf5f1" : lost ? "#ff9e98" : "#9ff5d6";
      ctx.fillText(hpDelta, x + 4, healthY + LINE_HEIGHT / 2, w - 8);
    }
    badgeRows.forEach((row, index) => {
      const top = y + 2 + lines.length * LINE_HEIGHT + healthHeight + index * 18;
      for (const {badge, offset} of row) drawConditionBadge(ctx, badge, x + 4 + offset, top);
    });
  }
}

export function drawHealthBar(ctx, hp, x, y, width, lost = 0, gained = 0, endHp = hp.current) {
  const ratio = value => Math.max(0, Math.min(1, value / hp.max));
  const now = ratio(hp.current);
  const end = ratio(endHp);
  const before = ratio(endHp + lost - gained);
  ctx.fillStyle = "#354a53";
  ctx.fillRect(x, y, width, 5);
  ctx.fillStyle = "#8ce2c3";
  ctx.fillRect(x, y, width * (end > before ? Math.min(now, before) : now), 5);
  if (before !== end) {
    ctx.fillStyle = end < before ? "rgba(255, 105, 105, .55)" : "rgba(122, 245, 134, .55)";
    ctx.fillRect(x + width * Math.min(before, end), y, width * Math.abs(before - end), 5);
  }
}
