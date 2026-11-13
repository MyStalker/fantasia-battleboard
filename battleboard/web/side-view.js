import {drawPortrait, regionColor, tokenOutline} from "./renderer.js";
import {formatDistance} from "./ruler.js";

const supportLabels = {ground: "Ground", terrain: "Elevated terrain", air: "Flying"};

export function sideBounds(state) {
  const scale = state.arena.feet_per_square;
  let bottom = Math.min(0, state.arena.side_map?.bottom_ft ?? 0);
  let top = Math.max(scale * 6, state.arena.side_map?.top_ft ?? 0);
  for (const {elevation_ft} of state.terrain) {
    bottom = Math.min(bottom, elevation_ft - scale);
    top = Math.max(top, elevation_ft + scale);
  }
  for (const {absolute_z_ft} of state.tokens) {
    bottom = Math.min(bottom, absolute_z_ft - scale);
    top = Math.max(top, absolute_z_ft + scale * 2);
  }
  return {bottom, top};
}

export function localGround(token, terrain) {
  let surface = -Infinity;
  for (const region of terrain) {
    const x = (token.x - region.x) / region.width;
    const y = (token.y - region.y) / region.height;
    const contains = region.shape === "circle" ? Math.hypot(x - .5, y - .5) <= .5
      : x >= 0 && x <= 1 && y >= 0 && y <= 1;
    if (contains && region.elevation_ft <= token.absolute_z_ft) surface = Math.max(surface, region.elevation_ft);
  }
  return surface === -Infinity ? 0 : surface;
}

export function sideTokenText(token, terrain) {
  if (!token) return "X position and elevation. Select a token for details.";
  if (token.kind === "object") return token.hide_name ? "Object" : token.name;
  const height = token.absolute_z_ft - localGround(token, terrain);
  return [token.name, `${formatDistance(token.absolute_z_ft)} altitude`,
    `${formatDistance(height)} above local ground`, supportLabels[token.support]].filter(Boolean).join(" · ");
}

export function sideMarkers(tokens, view, scale) {
  return tokens.map((token) => {
    const foot = view.top + (view.upper - token.absolute_z_ft) / scale * view.unit;
    const size = Math.max(16, Math.min(36, view.unit * .82));
    return {token, x: view.left + token.x * view.unit, y: foot - size / 2, foot, size};
  });
}

export function drawSideView(ctx, state, view, {image, grid, tokens, selected}) {
  const {width, height, left, top, unit, columns, rows, upper} = view;
  const scale = state.arena.feet_per_square;
  const right = left + columns * unit;
  const bottom = top + rows * unit;
  const altitudeY = (z) => top + (upper - z) / scale * unit;
  ctx.clearRect(0, 0, width, height);
  ctx.save();
  ctx.beginPath();
  ctx.rect(left, top, right - left, bottom - top);
  ctx.clip();
  ctx.fillStyle = "#24343b";
  ctx.fillRect(left, top, right - left, bottom - top);
  const map = state.arena.side_map;
  const art = map && image(map.asset_id);
  if (art) ctx.drawImage(art, left, altitudeY(map.top_ft), right - left, altitudeY(map.bottom_ft) - altitudeY(map.top_ft));

  if (grid) {
    const step = Math.max(1, Math.ceil(32 / unit));
    const altitudeStep = step * scale;
    const visibleLow = upper - (Math.min(height, bottom) - top) / unit * scale;
    const visibleHigh = upper - (Math.max(0, top) - top) / unit * scale;
    const first = Math.ceil(visibleLow / altitudeStep);
    const last = Math.floor(visibleHigh / altitudeStep);
    ctx.textAlign = "left";
    ctx.font = "12px Segoe UI, sans-serif";
    ctx.textBaseline = "bottom";
    for (let index = first; index <= last; index++) {
      const z = index * altitudeStep, y = altitudeY(z);
      ctx.fillStyle = z === 0 ? "#d8edf088" : "#d8edf038";
      ctx.fillRect(left, y, right - left, 1);
      const label = formatDistance(z);
      const x = Math.max(left, 0) + 4;
      ctx.fillStyle = "#10191ddd";
      ctx.fillRect(x, y - 16, ctx.measureText(label).width + 8, 16);
      ctx.fillStyle = "#e1ebea";
      ctx.fillText(label, x + 4, y - 1);
    }
    ctx.fillStyle = "#d8edf038";
    for (let x = Math.max(0, Math.ceil(-left / unit / step) * step); x <= Math.min(columns, (width - left) / unit); x += step) {
      ctx.fillRect(left + x * unit, top, 1, bottom - top);
    }
  }

  for (const region of state.terrain) {
    ctx.fillStyle = regionColor(region);
    ctx.fillRect(left + region.x * unit, altitudeY(region.elevation_ft), region.width * unit, 3);
  }
  ctx.restore();
  ctx.strokeStyle = "#6a8186";
  ctx.lineWidth = 1;
  ctx.strokeRect(left, top, right - left, bottom - top);

  for (const {token, x, y, foot, size} of sideMarkers(tokens, view, scale)) {
    const object = token.kind === "object";
    const name = object && token.hide_name ? "" : token.name;
    const flying = !object && token.support === "air";
    const groundY = altitudeY(localGround(token, state.terrain));
    if (flying && groundY > foot) {
      ctx.save();
      ctx.strokeStyle = "#c8bdf5";
      ctx.setLineDash([4, 4]);
      ctx.beginPath();
      ctx.moveTo(x, foot);
      ctx.lineTo(x, groundY);
      ctx.stroke();
      ctx.restore();
    }
    ctx.save();
    tokenOutline(ctx, token.kind, x, y, size, size);
    ctx.fillStyle = flying ? "#575179" : "#1a3038";
    ctx.fill();
    ctx.clip();
    const portrait = image(token.portrait_asset_id);
    if (portrait) drawPortrait(ctx, portrait, token.portrait_crop, x - size / 2, y - size / 2, size, size);
    else if (name) {
      ctx.fillStyle = "#f0f7f6";
      ctx.font = "650 14px Segoe UI, sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(Array.from(name.trim())[0]?.toUpperCase() ?? "?", x, y);
    }
    ctx.restore();
    ctx.strokeStyle = token.id === selected ? "#9ff5d6" : flying ? "#c8bdf5" : "#b3c8ce";
    ctx.lineWidth = token.id === selected ? 3 : 1.5;
    ctx.stroke();
    if (token.out_of_combat) {
      ctx.strokeStyle = "#ff4c58";
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.moveTo(x - size / 4, y - size / 4);
      ctx.lineTo(x + size / 4, y + size / 4);
      ctx.moveTo(x + size / 4, y - size / 4);
      ctx.lineTo(x - size / 4, y + size / 4);
      ctx.stroke();
    }
    if (name && (unit >= 14 || token.id === selected)) {
      ctx.font = "12px Segoe UI, sans-serif";
      ctx.textAlign = "left";
      ctx.textBaseline = "bottom";
      const labelWidth = Math.min(160, ctx.measureText(name).width);
      const labelX = Math.max(4, Math.min(width - labelWidth - 4, x - labelWidth / 2));
      const labelY = y - size / 2 - 3;
      ctx.fillStyle = "#10191ddd";
      ctx.fillRect(labelX - 4, labelY - 15, labelWidth + 8, 17);
      ctx.fillStyle = "#e1ebea";
      ctx.fillText(name, labelX, labelY, 160);
    }
  }
}
