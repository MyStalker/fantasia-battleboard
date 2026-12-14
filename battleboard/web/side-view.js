import {resourceRows, drawResourceRows, nativeResourceToken} from "./resources.js";
import {drawPortrait, regionColor} from "./renderer.js";
import {drawMapConditions, tokenConditions} from "./conditions.js";
import {drawHealthBar} from "./player-labels.js";
import {drawTrails} from "./tactical-map.js";
import {formatDistance, spatialDistance} from "./ruler.js";
import {DEFAULT_REACH_FT, tokenHeight, verticalGap} from "./reach.js";
import {burstRows} from "./effects.js";
import {waterBed, isWater} from "./geometry.js";
import {usesMystaria} from "./rulesets.js";

const supportLabels = {ground: "Ground", terrain: "Elevated terrain", air: "Flying",
  wading: "Wading", water_surface: "Water surface", swimming: "Swimming", submerged: "Submerged", climbing: "Climbing"};

export function sideBounds(state) {
  const scale = state.arena.feet_per_square;
  let bottom = Math.min(0, state.arena.side_map?.bottom_ft ?? 0);
  let top = Math.max(scale * 6, state.arena.side_map?.top_ft ?? 0);
  for (const region of state.terrain) {
    const {elevation_ft, height_ft, tactical} = region;
    bottom = Math.min(bottom, (waterBed(region) ?? elevation_ft) - scale);
    const blocking = tactical === "wall" || tactical === "obstacle";
    const extent = region.terrain_properties ? height_ft ?? 0 : blocking ? height_ft ?? 5 : 0;
    top = Math.max(top, elevation_ft + extent + scale);
  }
  for (const zone of state.mystaria_zones ?? []) {
    bottom=Math.min(bottom,zone.elevation_ft-scale);
    top=Math.max(top,zone.elevation_ft+(zone.height_ft??0)+scale);
  }
  for (const token of state.tokens) {
    const {absolute_z_ft} = token;
    const reach = usesMystaria(state) || token.kind === "object" || token.out_of_combat ? 0 : token.reach_ft ?? DEFAULT_REACH_FT;
    bottom = Math.min(bottom, absolute_z_ft - Math.max(scale, reach));
    top = Math.max(top, absolute_z_ft + tokenHeight(token, scale) + Math.max(scale, reach));
  }
  for (const effect of state.effects ?? []) {
    if (effect.center_z_ft === undefined) continue;
    const radius = Math.min(effect.radius_ft, 200000);
    bottom = Math.min(bottom, effect.center_z_ft - radius);
    top = Math.max(top, effect.center_z_ft + radius);
  }
  return {bottom, top};
}

export function localGround(token, terrain) {
  let surface = -Infinity, unknownBed = false;
  for (const region of terrain) {
    const x = (token.x - region.x) / region.width;
    const y = (token.y - region.y) / region.height;
    const contains = region.shape === "circle" ? Math.hypot(x - .5, y - .5) <= .5
      : x >= 0 && x <= 1 && y >= 0 && y <= 1;
    const ground = isWater(region) ? waterBed(region) : region.elevation_ft;
    if (contains && isWater(region) && ground == null) unknownBed = true;
    if (contains && ground != null && ground <= token.absolute_z_ft) surface = Math.max(surface, ground);
  }
  return surface === -Infinity ? unknownBed ? null : 0 : surface;
}

export function sideTokenText(token, terrain, scale) {
  if (!token) return "X position and elevation. Select a token for details.";
  const size = formatDistance(tokenHeight(token, scale));
  if (token.kind === "object") return `${token.hide_name ? "Object" : token.name} · ${size} tall · ${formatDistance(token.absolute_z_ft)} altitude`;
  const ground = localGround(token, terrain);
  const height = ground == null ? null : token.absolute_z_ft - ground;
  return [token.name, `${size} tall`, `${formatDistance(token.absolute_z_ft)} altitude`,
    height == null ? "Local ground unknown" : `${formatDistance(height)} above local ground`, supportLabels[token.support]].filter(Boolean).join(" · ");
}

export function sideMarkers(tokens, view, scale) {
  return tokens.map((token) => {
    const foot = view.top + (view.upper - token.absolute_z_ft) / scale * view.unit;
    const height = tokenHeight(token, scale) / scale * view.unit;
    const width = token.footprint.w * view.unit;
    return {token, x: view.left + token.x * view.unit, y: foot - height / 2, foot, width, height};
  });
}

export function sidePoint(point, view, scale) {
  return {x: (point.x - view.left) / view.unit, z: view.upper - (point.y - view.top) / view.unit * scale};
}

export function sideSupport(token, terrain) {
  const ground = localGround(token, terrain);
  if (ground == null) return null;
  if (Math.abs(ground - token.absolute_z_ft) > 1e-6) return "air";
  return ground === 0 ? "ground" : "terrain";
}

// Sample the visible elevation rows and find each row's horizontal boundary.
function drawVolume(ctx, view, scale, low, high, limit, horizontalDistance, paint) {
  const top = Math.max(0, Math.floor(view.top + (view.upper - high) / scale * view.unit));
  const bottom = Math.min(view.height, Math.ceil(view.top + (view.upper - low) / scale * view.unit));
  const pixels = 3;
  for (let y = top; y < bottom; y += pixels) {
    const height = Math.min(pixels, bottom - y);
    const {z} = sidePoint({x: view.left, y: y + height / 2}, view, scale);
    if (!horizontalDistance(0, z)) continue;
    let left = 0, right = limit;
    while (left < right) {
      const middle = Math.ceil((left + right) / 2);
      if (horizontalDistance(middle, z)) left = middle;
      else right = middle - 1;
    }
    paint(left, y, height);
  }
}

export function drawSideView(ctx, state, view, {image, grid, tokens, selected = null, effects = [], reach, reachable, highlighted, moves = [], tokenLabels = true, matte}) {
  const {width, height, left, top, unit, columns, rows, upper} = view;
  const scale = state.arena.feet_per_square;
  const right = left + columns * unit;
  const bottom = top + rows * unit;
  const altitudeY = (z) => top + (upper - z) / scale * unit;
  ctx.clearRect(0, 0, width, height);
  if (matte) {
    ctx.fillStyle = matte;
    ctx.fillRect(0, 0, width, height);
  }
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
    const bed = waterBed(region);
    if (bed != null) {
      const waterHeight = Math.max(1, (region.elevation_ft - bed) / scale * unit);
      const x = left + region.x * unit;
      ctx.fillStyle = regionColor(region) + "77";
      ctx.fillRect(x, altitudeY(region.elevation_ft), region.width * unit, waterHeight);
      ctx.fillStyle = regionColor(region);
      ctx.fillRect(x, altitudeY(region.elevation_ft), region.width * unit, 3);
      ctx.fillRect(x, altitudeY(bed), region.width * unit, 2);
    } else {
      const blocking = region.tactical === "wall" || region.tactical === "obstacle";
      const extent = region.terrain_properties ? region.height_ft ?? 0 : blocking ? region.height_ft ?? 5 : 0;
      const h = extent ? Math.max(3, extent / scale * unit) : 3;
      ctx.fillRect(left + region.x * unit, altitudeY(region.elevation_ft) - (extent ? h : 0), region.width * unit, h);
    }
  }
  for(const zone of state.mystaria_zones??[]){
    const h=Math.max(3,(zone.height_ft??0)/scale*unit),x=left+zone.x*unit,y=altitudeY(zone.elevation_ft)-h;
    ctx.save();ctx.fillStyle=(zone.color??"#ac83ec")+"38";ctx.strokeStyle=zone.color??"#ac83ec";
    ctx.lineWidth=2;ctx.setLineDash([5,4]);ctx.fillRect(x,y,zone.width*unit,h);ctx.strokeRect(x,y,zone.width*unit,h);ctx.restore();
  }
  drawTrails(ctx, moves, view, scale);
  if (reach) {
    const radius = reach.reach_ft ?? DEFAULT_REACH_FT;
    const base = reach.absolute_z_ft, bodyHeight = tokenHeight(reach, scale);
    const x = left + reach.x * unit, half = reach.footprint.w / 2;
    ctx.fillStyle = "#8ce2c340";
    drawVolume(ctx, view, scale, base - radius, base + bodyHeight + radius,
      Math.min(columns, Math.ceil(radius / scale)),
      (dx, z) => spatialDistance(dx, 0, verticalGap(base, bodyHeight, z, 0), scale) <= radius + 1e-9,
      (dx, y, h) => ctx.fillRect(x - (half + dx) * unit, y, 2 * (half + dx) * unit, h));
  }
  for (const effect of effects) {
    const center = effect.center_z_ft;
    const x = left + effect.x * unit;
    ctx.fillStyle = "#eeb56a55";
    if (center === undefined) {
      const row = [...burstRows(effect, state.arena, Math.min(effect.y, state.arena.height_squares - 1), Math.min(effect.y, state.arena.height_squares - 1))][0];
      if (row) ctx.fillRect(left + row.left * unit, altitudeY(0) - 2, (row.right - row.left + 1) * unit, 4);
    } else {
      drawVolume(ctx, view, scale, center - effect.radius_ft, center + effect.radius_ft,
        Math.min(columns, Math.ceil(effect.radius_ft / scale)),
        (dx, z) => spatialDistance(Math.max(1, dx), 1, z - center, scale) <= effect.radius_ft + 1e-9,
        (dx, y, h) => ctx.fillRect(x - dx * unit, y, dx * unit * 2, h));
    }
  }
  ctx.restore();
  ctx.strokeStyle = "#6a8186";
  ctx.lineWidth = 1;
  ctx.strokeRect(left, top, right - left, bottom - top);

  for (const {token, x, y, foot, width: bodyWidth, height: bodyHeight} of sideMarkers(tokens, view, scale)) {
    const w = Math.max(4, bodyWidth), h = Math.max(4, bodyHeight);
    const size = Math.min(w, h);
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
    ctx.beginPath();
    ctx.rect(x - w / 2, y - h / 2, w, h);
    ctx.fillStyle = flying ? "#575179" : "#1a3038";
    ctx.fill();
    ctx.clip();
    const portrait = image(token.portrait_asset_id);
    if (portrait) drawPortrait(ctx, portrait, token.portrait_crop, x - w / 2, y - h / 2, w, h);
    else if (name) {
      ctx.fillStyle = "#f0f7f6";
      ctx.font = "650 14px Segoe UI, sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(Array.from(name.trim())[0]?.toUpperCase() ?? "?", x, y);
    }
    if (highlighted?.has(token.id)) {
      ctx.fillStyle = "#e5464666";
      ctx.fillRect(x - w / 2, y - h / 2, w, h);
    }
    ctx.restore();
    ctx.strokeStyle = highlighted?.has(token.id) ? "#ff7773" : token.id === selected ? "#9ff5d6" : flying ? "#c8bdf5" : "#b3c8ce";
    ctx.lineWidth = highlighted?.has(token.id) || token.id === selected ? 3 : 1.5;
    ctx.stroke();
    if (reachable?.has(token.id)) {
      ctx.strokeStyle = "#8ce2c3";
      ctx.lineWidth = 2;
      ctx.strokeRect(x - w / 2 - 4, y - h / 2 - 4, w + 8, h + 8);
    }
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
    if (tokenLabels && !object) {
      let below = foot + 3;
      const native = nativeResourceToken(token,state);
      if (native.mystaria_resources) {
        const barWidth = Math.min(width, 132);
        below = drawResourceRows(ctx,resourceRows(native),Math.max(0,Math.min(width-barWidth,x-barWidth/2)),below,barWidth);
      } else if (token.hp?.current != null && token.hp.max > 0) {
        const barWidth = Math.min(width, Math.max(28, Math.min(w, 78)));
        const change = (state.dm_trail_hp ?? state.dm_turn_hp ?? state.turn_hp)?.[token.id];
        drawHealthBar(ctx, token.hp, Math.max(0, Math.min(width - barWidth, x - barWidth / 2)),
          below, barWidth, change?.lost, change?.gained, change?.end_hp);
        below += 8;
      }
      drawMapConditions(ctx, tokenConditions(token), state.combat?.elapsed_rounds, x, below, width);
    }
    if (tokenLabels && name && (unit >= 14 || token.id === selected)) {
      ctx.font = "12px Segoe UI, sans-serif";
      ctx.textAlign = "left";
      ctx.textBaseline = "bottom";
      const labelWidth = Math.min(160, ctx.measureText(name).width);
      const labelX = Math.max(4, Math.min(width - labelWidth - 4, x - labelWidth / 2));
      const labelY = y - h / 2 - 3;
      ctx.fillStyle = "#10191ddd";
      ctx.fillRect(labelX - 4, labelY - 15, labelWidth + 8, 17);
      ctx.fillStyle = "#e1ebea";
      ctx.fillText(name, labelX, labelY, 160);
    }
  }
  for (const effect of effects) {
    const x = left + effect.x * unit, y = altitudeY(effect.center_z_ft ?? 0);
    ctx.fillStyle = "#ffd193";
    ctx.fillRect(x - 6, y - 1, 12, 2);
    ctx.fillRect(x - 1, y - 6, 2, 12);
  }
}
