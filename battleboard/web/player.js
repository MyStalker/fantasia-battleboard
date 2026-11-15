import {embedBackup} from "./png-backup.js";
import {drawPortrait, renderBoard} from "./renderer.js";
import {drawPlayerLabels, layoutPlayerLabels} from "./player-labels.js";
import {drawTrails, movementText} from "./tactical-map.js";
import {drawBurst} from "./effects.js";
import {drawSideView, sideBounds, sideMarkers} from "./side-view.js";

export function playerMapLayout(view, width, crop) {
  const {width_squares: columns, height_squares: rows} = view.arena;
  let x = 0, y = 0, right = columns, bottom = rows;
  if (crop && view.tokens.length) {
    x = Math.max(0, Math.floor(Math.min(...view.tokens.map(t => t.x - t.footprint.w / 2))) - 2);
    y = Math.max(0, Math.floor(Math.min(...view.tokens.map(t => t.y - t.footprint.h / 2))) - 2);
    right = Math.min(columns, Math.ceil(Math.max(...view.tokens.map(t => t.x + t.footprint.w / 2))) + 2);
    bottom = Math.min(rows, Math.ceil(Math.max(...view.tokens.map(t => t.y + t.footprint.h / 2))) + 2);
  }
  const w = right - x, h = bottom - y;
  const span = width - 28;
  const height = Math.round(Math.min(960, Math.max(180, 66 + span * h / w)));
  const unit = Math.min(span / w, (height - 66) / h);
  return {width, height, unit, columns, rows, left: (width - w * unit) / 2 - x * unit,
    top: (height - 44 - h * unit) / 2 - y * unit,
    ...(crop && view.tokens.length && {clip: {x: (width - w * unit) / 2,
      y: (height - 44 - h * unit) / 2, w: w * unit, h: h * unit}})};
}
function drawInitiative(ctx, tracker, width, top, columns, rowHeight, artwork) {
  const {round, entries, hidden_turn} = tracker;
  const current = entries.find((entry) => entry.active);
  const columnWidth = (width - 28) / columns;
  const rows = Math.ceil(entries.length / columns);
  ctx.fillStyle = "#172429";
  ctx.fillRect(14, top, width - 28, 56 + rows * rowHeight);
  ctx.textBaseline = "middle";
  ctx.textAlign = "left";
  ctx.fillStyle = "#e1ebea";
  ctx.font = "bold 16px Segoe UI, sans-serif";
  ctx.fillText(round === null ? "Initiative" : `Initiative · Round ${round}`, 24, top + 16, width - 48);
  ctx.font = "bold 14px Segoe UI, sans-serif";
  ctx.fillStyle = "#8ce2c3";
  const turn = current ? `Current turn · ${current.name}` : hidden_turn ? "Current turn · Hidden combatant" : "No active turn";
  ctx.fillText(turn, 24, top + 39, width - 48);
  entries.forEach(({name, initiative, active, portrait_asset_id, portrait_crop}, index) => {
    const x = 14 + Math.floor(index / rows) * columnWidth;
    const y = top + 52 + (index % rows) * rowHeight;
    ctx.fillStyle = active ? "#2a4945" : index % 2 ? "#19282e" : "#202f35";
    ctx.fillRect(x + 3, y, columnWidth - 6, rowHeight - 2);
    const portrait = artwork.get(portrait_asset_id);
    if (portrait) {
      const size = rowHeight - 6;
      ctx.save();
      ctx.beginPath();
      ctx.arc(x + 10 + size / 2, y + 2 + size / 2, size / 2, 0, Math.PI * 2);
      ctx.clip();
      drawPortrait(ctx, portrait, portrait_crop, x + 10, y + 2, size, size);
      ctx.restore();
    }
    const indent = portrait ? rowHeight : 0;
    ctx.fillStyle = active ? "#a3f5d9" : "#e1ebea";
    ctx.font = `${active ? "bold " : ""}13px Segoe UI, sans-serif`;
    ctx.fillText(name, x + 10 + indent, y + (rowHeight - 2) / 2,
      columnWidth - 26 - indent - (initiative === null ? 0 : 52));
    if (initiative !== null) {
      ctx.textAlign = "right";
      ctx.fillText(String(initiative), x + columnWidth - 10, y + (rowHeight - 2) / 2, 56);
      ctx.textAlign = "left";
    }
  });
}

export async function makePlayerPng(view, grid, showTrails = true, {crop = false, legend = false, side = false, backup = true, resolution = 3} = {}) {
  const tracker = view.initiative;
  const trackerColumns = Math.max(1, Math.min(6, Math.ceil((tracker?.entries.length ?? 0) / 24)));
  const width = Math.max(760, 170 * trackerColumns + 28);
  let layout = playerMapLayout(view, width, crop && !side);
  let labelTokens = view.tokens;
  if (side) {
    const scale = view.arena.feet_per_square;
    const tokens = view.tokens.map(token => ({...token, absolute_z_ft: token.absolute_z_ft ?? 0}));
    const {bottom, top: upper} = sideBounds({...view, tokens});
    const rows = (upper - bottom) / scale;
    const span = width - 28;
    const height = Math.round(Math.max(180, Math.min(960, 66 + span * rows / layout.columns)));
    const unit = Math.min(span / layout.columns, (height - 66) / rows);
    layout = {...layout, height, unit, rows, upper,
      left: (width - layout.columns * unit) / 2, top: (height - rows * unit) / 2};
    labelTokens = sideMarkers(tokens, layout, scale).map(({token, y, height}, index) => ({
      ...view.tokens[index], x: token.x, y: (y - layout.top) / unit, footprint: {...token.footprint, h: height / unit},
    }));
    view = {...view, tokens};
  }
  const legendLines = legend ? [
    "HP bar · current health     − HP lost     + HP gained",
    ...(showTrails && view.movement?.length ? ["Dashed arrows · recent movement"] : []),
    ...(view.effects?.length ? ["Amber shading · spell template"] : []),
  ] : [];
  const legendHeight = legendLines.length ? 28 + legendLines.length * 17 : 0;
  const rowHeight = 25;
  const extraHeight = tracker ? 68 + Math.ceil(tracker.entries.length / trackerColumns) * rowHeight : 0;
  const artwork = new Map();
  try {
    for (const [alias, encoded] of Object.entries(view.assets)) {
      const bytes = Uint8Array.from(atob(encoded), (character) => character.charCodeAt(0));
      artwork.set(alias, await createImageBitmap(new Blob([bytes], {type: "image/png"})));
    }
    const canvas = document.createElement("canvas");
    const ctx = canvas.getContext("2d", {alpha: false});
    const labels = layoutPlayerLabels(ctx, labelTokens, layout);
    const recentMoves = (view.movement ?? []).slice(-5);
    const recapHeight = recentMoves.length ? 36 + recentMoves.length * 19 : 0;
    const totalHeight = labels.height + legendHeight + recapHeight + extraHeight;
    const scale = Math.min(resolution, 16000 / totalHeight);
    canvas.width = width * scale;
    canvas.height = Math.ceil(totalHeight * scale);
    ctx.scale(scale, scale);
    ctx.fillStyle = "#10191d";
    ctx.fillRect(0, 0, width, totalHeight);
    ctx.save();
    if (layout.clip) {
      const {x, y, w, h} = layout.clip;
      ctx.beginPath();
      ctx.rect(x, y, w, h);
      ctx.clip();
    }
    const image = alias => artwork.get(alias);
    if (side) {
      const moves = showTrails ? (view.movement ?? []).filter(move => move.from.absolute_z_ft !== undefined) : [];
      drawSideView(ctx, view, layout, {grid, image, tokens: view.tokens, effects: view.effects,
        moves, tokenLabels: false, matte: "#10191d"});
    } else renderBoard(ctx, view, layout, {grid, image, matte: "#10191d", tokenLabels: false,
      drawOverlay: () => {
        for (const effect of view.effects ?? []) drawBurst(ctx, effect, view.arena, layout, false);
        if (showTrails) drawTrails(ctx, view.movement ?? [], layout);
      }});
    ctx.restore();
    drawPlayerLabels(ctx, labels.labels);
    if (legendLines.length) {
      ctx.fillStyle = "#e1ebea";
      ctx.font = "bold 14px Segoe UI, sans-serif";
      ctx.fillText("Legend", 24, labels.height + 12);
      ctx.font = "12px Segoe UI, sans-serif";
      legendLines.forEach((line, index) => ctx.fillText(line, 24, labels.height + 31 + 17 * index, width - 48));
    }
    const recapTop = labels.height + legendHeight;
    if (recentMoves.length) {
      ctx.textAlign = "left";
      ctx.textBaseline = "middle";
      ctx.fillStyle = "#e1ebea";
      ctx.font = "bold 14px Segoe UI, sans-serif";
      ctx.fillText("Recent movement", 24, recapTop + 14);
      ctx.font = "12px Segoe UI, sans-serif";
      recentMoves.forEach((move, index) => ctx.fillText(movementText(move), 24, recapTop + 35 + 19 * index, width - 48));
    }
    if (tracker) {
      drawInitiative(ctx, tracker, width, recapTop + recapHeight, trackerColumns, rowHeight, artwork);
    }
    const png = await new Promise((resolve, reject) => {
      canvas.toBlob((blob) => blob ? resolve(blob) : reject(new Error("Could not create the player PNG.")), "image/png");
    });
    return backup ? embedBackup(png, view.backup) : png;
  } finally {
    for (const image of artwork.values()) image.close();
  }
}
