const clamp = (value, minimum, maximum) => Math.min(maximum, Math.max(minimum, value));

function placeAxis(value, delta, size, limit, center, snap) {
  const offset = center ? size / 2 : 0;
  if (snap) {
    return clamp(Math.round(value + delta - offset), 0, Math.floor(limit - size)) + offset;
  }
  return clamp(Math.round((value + delta) * 100) / 100, offset, limit - (center ? offset : size));
}

export function regionColor(region) {
  return region.color ?? (region.elevation_ft < 0 ? "#b67d4e" : "#42a79e");
}

export function drawPortrait(ctx, image, crop, x, y, width, height) {
  const zoom = crop?.zoom ?? 1;
  const scale = Math.max(width / image.naturalWidth, height / image.naturalHeight) * zoom;
  const sourceWidth = width / scale;
  const sourceHeight = height / scale;
  const left = clamp((crop?.x ?? .5) * image.naturalWidth - sourceWidth / 2, 0, image.naturalWidth - sourceWidth);
  const top = clamp((crop?.y ?? .5) * image.naturalHeight - sourceHeight / 2, 0, image.naturalHeight - sourceHeight);
  ctx.drawImage(image, left, top, sourceWidth, sourceHeight, x, y, width, height);
}

export class Board {
  constructor(canvas, {select, move, artChanged}) {
    this.canvas = canvas;
    this.context = canvas.getContext("2d");
    this.select = select;
    this.move = move;
    this.artChanged = artChanged;
    this.artwork = new Map();
    this.grid = true;
    this.snap = {token: false, region: false};
    this.pan = {x: 0, y: 0};
    this.zoom = 1;
    new ResizeObserver(() => this.draw()).observe(canvas);
    canvas.addEventListener("pointerdown", (event) => this.start(event));
    canvas.addEventListener("pointermove", (event) => this.drag(event));
    canvas.addEventListener("pointerup", (event) => this.end(event, true));
    canvas.addEventListener("pointercancel", (event) => this.end(event, false));
    canvas.addEventListener("lostpointercapture", (event) => this.end(event, false));
    canvas.addEventListener("wheel", (event) => {
      if (!this.state || this.pointer) return;
      event.preventDefault();
      this.changeZoom(event.deltaY < 0 ? 1.15 : 1 / 1.15, this.point(event));
    }, {passive: false});
  }

  update(state, selected, selectedTerrain) {
    if (!this.state || this.state.arena.width_squares !== state.arena.width_squares ||
        this.state.arena.height_squares !== state.arena.height_squares) {
      this.pan = {x: 0, y: 0};
      this.zoom = 1;
    }
    this.state = state;
    this.selected = selected;
    this.selectedTerrain = selectedTerrain;
    // Assets are served by their registered IDs. Undo can register an earlier asset again.
    for (const [id, image] of this.artwork) {
      if (!Object.hasOwn(state.assets, id) || image.failed) this.artwork.delete(id);
    }
    this.draw();
  }

  image(id) {
    if (!id || !Object.hasOwn(this.state.assets, id)) return null;
    if (!this.artwork.has(id)) {
      const image = new Image();
      this.artwork.set(id, image);
      image.onload = () => { this.draw(); this.artChanged(); };
      image.onerror = () => { image.failed = true; this.artChanged(); };
      image.src = "/api/art?id=" + encodeURIComponent(id);
    }
    const image = this.artwork.get(id);
    return image.naturalWidth ? image : null;
  }

  view() {
    const {width_squares: columns, height_squares: rows} = this.state.arena;
    const {clientWidth: width, clientHeight: height} = this.canvas;
    const fit = Math.max(.001, Math.min((width - 54) / columns, (height - 54) / rows));
    const unit = this.zoom * fit;
    return {width, height, unit, left: (width - columns * unit) / 2 + this.pan.x,
      top: (height - rows * unit) / 2 + this.pan.y, columns, rows};
  }

  fit() {
    this.pan = {x: 0, y: 0};
    this.zoom = 1;
    this.draw();
  }

  changeZoom(factor, anchor) {
    if (!this.state) return;
    const view = this.view();
    anchor ??= {x: view.width / 2, y: view.height / 2};
    const next = clamp(this.zoom * factor, .25, 12);
    const ratio = next / this.zoom;
    this.pan.x = anchor.x - view.width / 2 + (view.width / 2 + this.pan.x - anchor.x) * ratio;
    this.pan.y = anchor.y - view.height / 2 + (view.height / 2 + this.pan.y - anchor.y) * ratio;
    this.zoom = next;
    this.draw();
  }

  draw() {
    if (!this.state) return;
    const {width, height, unit, left, top, columns, rows} = this.view();
    const ratio = window.devicePixelRatio || 1;
    const pixels = [Math.round(width * ratio), Math.round(height * ratio)];
    if (this.canvas.width !== pixels[0] || this.canvas.height !== pixels[1]) {
      [this.canvas.width, this.canvas.height] = pixels;
    }
    const ctx = this.context;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, width, height);
    ctx.save();
    ctx.beginPath();
    ctx.rect(left, top, columns * unit, rows * unit);
    ctx.clip();
    ctx.fillStyle = "#24343b";
    ctx.fillRect(left, top, columns * unit, rows * unit);
    const image = this.image(this.state.arena.background_asset_id);
    if (image) ctx.drawImage(image, left, top, columns * unit, rows * unit);
    for (const region of this.state.terrain) {
      const ghost = this.dragPosition("region", region.id);
      const x = left + (ghost?.x ?? region.x) * unit, y = top + (ghost?.y ?? region.y) * unit;
      const w = region.width * unit, h = region.height * unit;
      const circle = region.shape === "circle";
      ctx.beginPath();
      if (circle) ctx.ellipse(x + w / 2, y + h / 2, w / 2, h / 2, 0, 0, Math.PI * 2);
      else ctx.rect(x, y, w, h);
      ctx.fillStyle = regionColor(region) + "6c";
      ctx.fill();
      ctx.strokeStyle = region.id === this.selectedTerrain ? "#ffe0a7" : (region.color ?? "#a6d8cc");
      ctx.lineWidth = region.id === this.selectedTerrain ? 2 : 1;
      ctx.stroke();
      if (w >= 44 && h >= 25) {
        const label = `${region.elevation_ft} ft`;
        if (circle) this.label(ctx, label, x + w / 2, y + h / 2 - 8, "center", w - 10);
        else this.label(ctx, label, x + 5, y + 6, "left", w - 10);
      }
    }
    if (this.grid && unit >= 7) this.drawGrid(ctx, {width, height, unit, left, top, columns, rows});
    ctx.restore();
    ctx.strokeStyle = "#6a8186";
    ctx.lineWidth = 1;
    ctx.strokeRect(left, top, columns * unit, rows * unit);
    for (const token of this.orderedTokens()) this.drawToken(ctx, token, unit, left, top, width, height);
  }

  drawGrid(ctx, {width, height, unit, left, top, columns, rows}) {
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

  orderedTokens() {
    const tokens = this.state.tokens.filter((token) => token.id !== this.selected);
    const selected = this.state.tokens.find((token) => token.id === this.selected);
    if (selected) tokens.push(selected);
    return tokens;
  }

  drawToken(ctx, token, unit, left, top, viewWidth, viewHeight) {
    const ghost = this.dragPosition("token", token.id);
    const x = left + (ghost?.x ?? token.x) * unit, y = top + (ghost?.y ?? token.y) * unit;
    const w = Math.max(16, token.footprint.w * unit), h = Math.max(16, token.footprint.h * unit);
    if (x + w / 2 < 0 || x - w / 2 > viewWidth || y + h / 2 < 0 || y - h / 2 > viewHeight) return;
    ctx.save();
    ctx.beginPath();
    ctx.ellipse(x, y, Math.max(6, w / 2 - 2), Math.max(6, h / 2 - 2), 0, 0, Math.PI * 2);
    ctx.fillStyle = token.support === "air" ? "#575179" : "#1a3038";
    ctx.fill();
    ctx.clip();
    const portrait = this.image(token.portrait_asset_id);
    if (portrait) {
      drawPortrait(ctx, portrait, token.portrait_crop, x - w / 2, y - h / 2, w, h);
    } else {
      ctx.fillStyle = "#f0f7f6";
      ctx.font = `650 ${clamp(Math.min(w, h) * .45, 9, 24)}px Segoe UI, sans-serif`;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(Array.from(token.name.trim())[0].toUpperCase(), x, y);
    }
    ctx.restore();
    ctx.strokeStyle = token.id === this.selected ? "#9ff5d6" : "#b3c8ce";
    ctx.lineWidth = token.id === this.selected ? 3 : 1.5;
    ctx.stroke();
    if (unit < 14 && token.id !== this.selected) return;
    const stats = [];
    if (token.hp?.current != null || token.hp?.max != null) {
      stats.push(`HP ${token.hp.current ?? "—"}/${token.hp.max ?? "—"}`);
    }
    if (token.ac != null) stats.push(`AC ${token.ac}`);
    if (token.absolute_z_ft !== 0 || token.support === "air") stats.push(`${token.absolute_z_ft} ft`);
    this.label(ctx, token.name, x, y + h / 2 + 4);
    if (stats.length) this.label(ctx, stats.join(" · "), x, y + h / 2 + 22);
  }

  label(ctx, label, x, y, align = "center", max = 166) {
    ctx.font = "12px Segoe UI, sans-serif";
    let text = label;
    while (text.length > 1 && ctx.measureText(text).width > max) text = text.slice(0, -2) + "…";
    const width = ctx.measureText(text).width;
    const left = align === "center" ? x - width / 2 : x;
    ctx.fillStyle = "#101b20ed";
    ctx.fillRect(left - 4, y, width + 8, 17);
    ctx.fillStyle = "#eaf5f1";
    ctx.textAlign = "left";
    ctx.textBaseline = "top";
    ctx.fillText(text, left, y + 1);
  }

  point(event) {
    const bounds = this.canvas.getBoundingClientRect();
    return {x: event.clientX - bounds.left, y: event.clientY - bounds.top};
  }

  dragPosition(kind, id) {
    return this.pointer?.kind === kind && this.pointer.target.id === id ? this.pointer.position : null;
  }

  targetAt(start, view) {
    const token = this.orderedTokens().reverse().find((item) =>
      Math.abs(start.x - (view.left + item.x * view.unit)) <= Math.max(8, item.footprint.w * view.unit / 2) &&
      Math.abs(start.y - (view.top + item.y * view.unit)) <= Math.max(8, item.footprint.h * view.unit / 2));
    if (token) return {kind: "token", target: token};
    const worldX = (start.x - view.left) / view.unit;
    const worldY = (start.y - view.top) / view.unit;
    const region = this.state.terrain.findLast((item) => {
      const x = (worldX - item.x) / item.width;
      const y = (worldY - item.y) / item.height;
      if (item.shape === "circle") return Math.hypot(x - .5, y - .5) <= .5;
      return x >= 0 && x <= 1 && y >= 0 && y <= 1;
    });
    return region ? {kind: "region", target: region} : {};
  }

  start(event) {
    if (!this.state || this.pointer || event.button !== 0) return;
    const start = this.point(event);
    const view = this.view();
    const {kind, target} = event.altKey ? {} : this.targetAt(start, view);
    if (target) this.select(kind, target.id);
    this.pointer = {id: event.pointerId, start, pan: {...this.pan}, kind, target, view,
      revision: this.state.revision, position: null};
    this.canvas.setPointerCapture(event.pointerId);
  }

  drag(event) {
    const pointer = this.pointer;
    if (!pointer || pointer.id !== event.pointerId) return;
    const point = this.point(event), dx = point.x - pointer.start.x, dy = point.y - pointer.start.y;
    if (!pointer.active && Math.hypot(dx, dy) < 3) return;
    pointer.active = true;
    this.canvas.classList.add("dragging");
    if (pointer.target) {
      const {kind, target, view} = pointer;
      const center = kind === "token";
      const width = center ? target.footprint.w : target.width;
      const height = center ? target.footprint.h : target.height;
      pointer.position = {
        x: placeAxis(target.x, dx / view.unit, width, view.columns, center, this.snap[kind]),
        y: placeAxis(target.y, dy / view.unit, height, view.rows, center, this.snap[kind]),
      };
    } else {
      this.pan = {x: pointer.pan.x + dx, y: pointer.pan.y + dy};
    }
    this.draw();
  }

  end(event, commit) {
    const pointer = this.pointer;
    if (!pointer || pointer.id !== event.pointerId) return;
    this.pointer = null;
    this.canvas.classList.remove("dragging");
    if (!commit && !pointer.target) this.pan = pointer.pan;
    const {position, target, kind, revision} = pointer;
    if (commit && position && (position.x !== target.x || position.y !== target.y)) {
      this.move(kind, target, position, revision);
    }
    this.draw();
  }
}
