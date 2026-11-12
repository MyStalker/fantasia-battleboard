import {renderBoard} from "./renderer.js";

export async function makePlayerPng(view, grid) {
  const {width_squares: columns, height_squares: rows} = view.arena;
  const width = 420;
  const height = Math.round(Math.min(560, Math.max(180, 66 + (width - 28) * rows / columns)));
  const unit = Math.min((width - 28) / columns, (height - 66) / rows);
  const layout = {width, height, unit, columns, rows,
    left: (width - columns * unit) / 2, top: (height - 44 - rows * unit) / 2};
  const artwork = new Map();
  try {
    for (const [alias, encoded] of Object.entries(view.assets)) {
      const bytes = Uint8Array.from(atob(encoded), (character) => character.charCodeAt(0));
      artwork.set(alias, await createImageBitmap(new Blob([bytes], {type: "image/png"})));
    }
    const canvas = document.createElement("canvas");
    const scale = 3;
    canvas.width = width * scale;
    canvas.height = height * scale;
    const ctx = canvas.getContext("2d", {alpha: false});
    ctx.scale(scale, scale);
    renderBoard(ctx, view, layout, {grid, image: (alias) => artwork.get(alias), matte: "#10191d", labelScale: 1.4});
    return await new Promise((resolve, reject) => {
      canvas.toBlob((blob) => blob ? resolve(blob) : reject(new Error("Could not create the player PNG.")), "image/png");
    });
  } finally {
    for (const image of artwork.values()) image.close();
  }
}
