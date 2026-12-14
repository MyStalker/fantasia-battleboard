import {resourceRows, drawResourceRows, nativeResourceToken} from "./resources.js";
import {drawMapConditions, tokenConditions} from "./conditions.js";
import {drawHealthBar} from "./player-labels.js";
import {terrainColors, isWater} from "./geometry.js";

const clamp = (value, minimum, maximum) => Math.min(maximum, Math.max(minimum, value));

export function regionColor(region) {
  const tacticalColors = {difficult: "#c39e5d", hazard: "#dc7676", wall: "#8697a6", obstacle: "#9c87b8"};
  return region.color ?? terrainColors[region.terrain_properties?.category] ?? tacticalColors[region.tactical] ?? (region.elevation_ft < 0 ? "#b67d4e" : "#42a79e");
}

export function drawPortrait(ctx, image, crop, x, y, width, height) {
  const zoom = crop?.zoom ?? 1;
  const imageWidth = image.naturalWidth ?? image.width;
  const imageHeight = image.naturalHeight ?? image.height;
  const scale = Math.max(width / imageWidth, height / imageHeight) * zoom;
  const sourceWidth = width / scale;
  const sourceHeight = height / scale;
  const left = clamp((crop?.x ?? .5) * imageWidth - sourceWidth / 2, 0, imageWidth - sourceWidth);
  const top = clamp((crop?.y ?? .5) * imageHeight - sourceHeight / 2, 0, imageHeight - sourceHeight);
  ctx.drawImage(image, left, top, sourceWidth, sourceHeight, x, y, width, height);
}

export function tokenOutline(ctx, kind, x, y, width, height) {
  const halfWidth = Math.max(6, width / 2 - 2);
  const halfHeight = Math.max(6, height / 2 - 2);
  ctx.beginPath();
  if (kind === "object") ctx.rect(x - halfWidth, y - halfHeight, halfWidth * 2, halfHeight * 2);
  else ctx.ellipse(x, y, halfWidth, halfHeight, 0, 0, Math.PI * 2);
}

export function renderBoard(ctx, state, view, {
  image, grid, matte, tokens = state.tokens, selected = null, selectedTerrain = null,
  dragPosition = () => null, drawOverlay, highlightedTokens, reachableTokens, labelScale = 1, tokenLabels = true,
}) {
  const {width, height, unit, left, top, columns, rows} = view;
  ctx.clearRect(0, 0, width, height);
  if (matte) {
    ctx.fillStyle = matte;
    ctx.fillRect(0, 0, width, height);
  }
  ctx.save();
  ctx.beginPath();
  ctx.rect(left, top, columns * unit, rows * unit);
  ctx.clip();
  ctx.fillStyle = "#24343b";
  ctx.fillRect(left, top, columns * unit, rows * unit);
  const background = image(state.arena.background_asset_id);
  if (background) ctx.drawImage(background, left, top, columns * unit, rows * unit);
  for (const region of state.terrain) {
    const ghost = dragPosition("region", region.id);
    const x = left + (ghost?.x ?? region.x) * unit, y = top + (ghost?.y ?? region.y) * unit;
    const w = region.width * unit, h = region.height * unit;
    const circle = region.shape === "circle";
    ctx.beginPath();
    if (circle) ctx.ellipse(x + w / 2, y + h / 2, w / 2, h / 2, 0, 0, Math.PI * 2);
    else ctx.rect(x, y, w, h);
    ctx.fillStyle = regionColor(region) + "6c";
    ctx.fill();
    ctx.strokeStyle = region.id === selectedTerrain ? "#ffe0a7" : (region.color ?? "#a6d8cc");
    ctx.lineWidth = region.id === selectedTerrain ? 2 : 1;
    ctx.stroke();
    if (w >= 44 && h >= 25) {
      const label = region.mystaria_medium ? region.mystaria_medium.phase.replaceAll("_"," ") : isWater(region) ? `Water · ${region.terrain_properties.water_depth_ft ?? "?"} ft deep` : `${region.elevation_ft} ft`;
      if (circle) drawLabel(ctx, label, x + w / 2, y + h / 2 - 8 * labelScale, "center", w - 10, width, labelScale);
      else drawLabel(ctx, label, x + 5, y + 6, "left", w - 10, width, labelScale);
    }
  }
  for (const zone of state.mystaria_zones ?? []) {
    const x=left+zone.x*unit,y=top+zone.y*unit,w=zone.width*unit,h=zone.height*unit;
    ctx.save();ctx.beginPath();
    if(zone.shape==="circle")ctx.ellipse(x+w/2,y+h/2,w/2,h/2,0,0,2*Math.PI);
    else ctx.rect(x,y,w,h);
    ctx.strokeStyle=zone.color??"#ac83ec";ctx.fillStyle=(zone.color??"#ac83ec")+"38";
    ctx.lineWidth=2;ctx.setLineDash([5,4]);ctx.fill();ctx.stroke();ctx.restore();
    if(w>=44&&h>=25)drawLabel(ctx,zone.name??"Effect",x+w/2,y+5,"center",w-8,width,labelScale);
  }
  drawOverlay?.();
  if (grid && unit >= 7) drawGrid(ctx, {width, height, unit, left, top, columns, rows});
  ctx.restore();
  ctx.strokeStyle = "#6a8186";
  ctx.lineWidth = 1;
  ctx.strokeRect(left, top, columns * unit, rows * unit);
  for (const token of tokens) {
    drawToken(ctx, nativeResourceToken(token,state), view, {image, selected, dragPosition, labelScale, tokenLabels, elapsed: state.combat?.elapsed_rounds,
      hpChange: (state.dm_trail_hp ?? state.dm_turn_hp ?? state.turn_hp)?.[token.id],
      highlighted: highlightedTokens?.has(token.id), reachable: reachableTokens?.has(token.id)});
  }
}

function drawGrid(ctx, {width, height, unit, left, top, columns, rows}) {
  ctx.beginPath();
  for (let x = Math.max(0, Math.floor(-left / unit)); x <= Math.min(columns, (width - left) / unit); x++) {
    ctx.moveTo(left + x * unit, top);
    ctx.lineTo(left + x * unit, top + rows * unit);
  }
  for (let y = Math.max(0, Math.floor(-top / unit)); y <= Math.min(rows, (height - top) / unit); y++) {
    ctx.moveTo(left, top + y * unit);
    ctx.lineTo(left + columns * unit, top + y * unit);
  }
  ctx.strokeStyle = "#d8edf032";
  ctx.lineWidth = 1;
  ctx.stroke();
}

function drawToken(ctx, token, {unit, left, top, width: viewWidth, height: viewHeight}, {
  image, selected, dragPosition, labelScale, highlighted, reachable, tokenLabels, elapsed, hpChange,
}) {
  const ghost = dragPosition("token", token.id);
  const x = left + (ghost?.x ?? token.x) * unit, y = top + (ghost?.y ?? token.y) * unit;
  const w = Math.max(16, token.footprint.w * unit), h = Math.max(16, token.footprint.h * unit);
  if (x + w / 2 < 0 || x - w / 2 > viewWidth || y + h / 2 < 0 || y - h / 2 > viewHeight) return;
  ctx.save();
  const object = token.kind === "object";
  const hideName = object && token.hide_name === true;
  const name = hideName ? null : token.name;
  tokenOutline(ctx, token.kind, x, y, w, h);
  ctx.fillStyle = !object && token.support === "air" ? "#575179" : "#1a3038";
  ctx.fill();
  ctx.clip();
  const portrait = image(token.portrait_asset_id);
  if (portrait) {
    drawPortrait(ctx, portrait, token.portrait_crop, x - w / 2, y - h / 2, w, h);
  } else if (!hideName) {
    ctx.fillStyle = "#f0f7f6";
    ctx.font = `650 ${clamp(Math.min(w, h) * .45, 9 * labelScale, 24)}px Segoe UI, sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(name ? Array.from(name.trim())[0].toUpperCase() : "?", x, y);
  }
  if (highlighted) {
    ctx.fillStyle = "#e546464d";
    ctx.fillRect(x - w / 2, y - h / 2, w, h);
  }
  ctx.restore();
  ctx.strokeStyle = highlighted ? "#ff7773" : token.id === selected ? "#9ff5d6" : "#b3c8ce";
  ctx.lineWidth = highlighted || token.id === selected ? 3 : 1.5;
  ctx.stroke();
  if (reachable) {
    tokenOutline(ctx, token.kind, x, y, w + 8, h + 8);
    ctx.strokeStyle = "#8ce2c3";
    ctx.lineWidth = 2;
    ctx.stroke();
  }
  if (token.out_of_combat) drawOutOfCombat(ctx, x, y, Math.min(w, h));
  if (!tokenLabels || (unit < 14 && token.id !== selected)) return;
  const labelY = y + h / 2 + 4;
  if (name) drawLabel(ctx, name, x, labelY, "center", 166, viewWidth, labelScale);
  if (object) return;
  const stats = [];
  if (!token.mystaria_resources && (token.hp?.current != null || token.hp?.max != null)) {
    stats.push(`HP ${token.hp.current ?? "—"}/${token.hp.max ?? "—"}`);
  }
  if (token.ac != null) stats.push(`AC ${token.ac}`);
  if (token.absolute_z_ft != null && (token.absolute_z_ft !== 0 || token.support === "air")) stats.push(`${token.absolute_z_ft} ft`);
  if (stats.length) {
    drawLabel(ctx, stats.join(" · "), x, labelY + (name ? 18 * labelScale : 0), "center", 166, viewWidth, labelScale);
  }
  let below = labelY + (Boolean(name) + Boolean(stats.length)) * 18 * labelScale;
  if (token.mystaria_resources) {
    const width = Math.min(viewWidth, 132);
    below = drawResourceRows(ctx, resourceRows(token), clamp(x - width/2, 0, viewWidth-width), below, width);
  } else if (token.hp?.current != null && token.hp.max > 0) {
    const width = Math.min(viewWidth, Math.max(28, Math.min(w, 78)));
    drawHealthBar(ctx, token.hp, clamp(x - width / 2, 0, viewWidth - width), below, width,
      hpChange?.lost, hpChange?.gained, hpChange?.end_hp);
    below += 8;
  }
  drawMapConditions(ctx, tokenConditions(token), elapsed, x, below, viewWidth);
}

function drawOutOfCombat(ctx, x, y, size) {
  const arm = size * .34;
  const width = clamp(size * .09, 3, 16);
  ctx.save();
  ctx.beginPath();
  ctx.moveTo(x - arm, y - arm);
  ctx.lineTo(x + arm, y + arm);
  ctx.moveTo(x + arm, y - arm);
  ctx.lineTo(x - arm, y + arm);
  ctx.lineCap = "round";
  ctx.strokeStyle = "#280e14";
  ctx.lineWidth = width + 2;
  ctx.stroke();
  ctx.strokeStyle = "#ff4c58";
  ctx.lineWidth = width;
  ctx.stroke();
  ctx.restore();
}

function drawLabel(ctx, label, x, y, align, max, viewportWidth, scale) {
  ctx.font = `${12 * scale}px Segoe UI, sans-serif`;
  let text = label;
  while (text.length > 1 && ctx.measureText(text).width > max) text = text.slice(0, -2) + "…";
  const width = ctx.measureText(text).width;
  const anchor = align === "center" ? x - width / 2 : x;
  const left = clamp(anchor, 4, viewportWidth - width - 4);
  ctx.fillStyle = "#101b20ed";
  ctx.fillRect(left - 4, y, width + 8, 17 * scale);
  ctx.fillStyle = "#eaf5f1";
  ctx.textAlign = "left";
  ctx.textBaseline = "top";
  ctx.fillText(text, left, y + 1);
}
