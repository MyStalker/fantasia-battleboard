import {renderBoard} from "./renderer.js";

function drawInitiative(ctx, tracker, width, top, columns, rowHeight) {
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
  entries.forEach(({name, initiative, active}, index) => {
    const x = 14 + Math.floor(index / rows) * columnWidth;
    const y = top + 52 + (index % rows) * rowHeight;
    ctx.fillStyle = active ? "#2a4945" : index % 2 ? "#19282e" : "#202f35";
    ctx.fillRect(x + 3, y, columnWidth - 6, rowHeight - 2);
    ctx.fillStyle = active ? "#a3f5d9" : "#e1ebea";
    ctx.font = `${active ? "bold " : ""}13px Segoe UI, sans-serif`;
    ctx.fillText(name, x + 10, y + (rowHeight - 2) / 2, columnWidth - 26 - (initiative === null ? 0 : 42));
    if (initiative !== null) {
      ctx.textAlign = "right";
      ctx.fillText(String(initiative), x + columnWidth - 10, y + (rowHeight - 2) / 2, 56);
      ctx.textAlign = "left";
    }
  });
}

export async function makePlayerPng(view, grid) {
  const {width_squares: columns, height_squares: rows} = view.arena;
  const tracker = view.initiative;
  const trackerColumns = Math.max(1, Math.min(6, Math.ceil((tracker?.entries.length ?? 0) / 24)));
  const width = Math.max(420, 170 * trackerColumns + 28);
  const height = Math.round(Math.min(560, Math.max(180, 66 + (420 - 28) * rows / columns)));
  const unit = Math.min((420 - 28) / columns, (height - 66) / rows);
  const layout = {width, height, unit, columns, rows,
    left: (width - columns * unit) / 2, top: (height - 44 - rows * unit) / 2};
  const rowHeight = 23;
  const extraHeight = tracker ? 68 + Math.ceil(tracker.entries.length / trackerColumns) * rowHeight : 0;
  const artwork = new Map();
  try {
    for (const [alias, encoded] of Object.entries(view.assets)) {
      const bytes = Uint8Array.from(atob(encoded), (character) => character.charCodeAt(0));
      artwork.set(alias, await createImageBitmap(new Blob([bytes], {type: "image/png"})));
    }
    const canvas = document.createElement("canvas");
    const scale = height + extraHeight > 5000 ? 2 : 3;
    canvas.width = width * scale;
    canvas.height = (height + extraHeight) * scale;
    const ctx = canvas.getContext("2d", {alpha: false});
    ctx.scale(scale, scale);
    renderBoard(ctx, view, layout, {grid, image: (alias) => artwork.get(alias), matte: "#10191d", labelScale: 1.4});
    if (tracker) {
      ctx.fillStyle = "#10191d";
      ctx.fillRect(0, height, width, extraHeight);
      drawInitiative(ctx, tracker, width, height, trackerColumns, rowHeight);
    }
    return await new Promise((resolve, reject) => {
      canvas.toBlob((blob) => blob ? resolve(blob) : reject(new Error("Could not create the player PNG.")), "image/png");
    });
  } finally {
    for (const image of artwork.values()) image.close();
  }
}
