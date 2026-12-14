import {renderBoard} from "./renderer.js";
import {gridCell,brushLine,fillRectangle,MAX_PAINT_TILES} from "./terrain-paint.js";
import {usesPathfinder, usesMystaria} from "./rulesets.js";
import {measureBodyGeometry} from "./geometry.js";
import {drawMovementPath} from "./movement.js";
import {drawMeasurementLabel, drawRuler, formatDistance, measurePath, rulerPoint} from "./ruler.js";
import {DEFAULT_REACH_FT, drawReach, measureRange, rangeIsWithinReach} from "./reach.js";
import {burstOrigin, drawBurst, touchesBurst} from "./effects.js";
import {drawSideView, sideBounds, sideMarkers, sidePoint, sideSupport} from "./side-view.js";
import {dragMovement, drawSight, drawTrails, movementText, sightStatus} from "./tactical-map.js";

const clamp = (value, minimum, maximum) => Math.min(maximum, Math.max(minimum, value));

function placeAxis(value, delta, size, limit, center, snap) {
  const offset = center ? size / 2 : 0;
  if (snap) {
    return clamp(Math.round(value + delta - offset), 0, Math.floor(limit - size)) + offset;
  }
  return clamp(Math.round((value + delta) * 100) / 100, offset, limit - (center ? offset : size));
}

export class Board {
  constructor(canvas, {select, move, artChanged, measured, rangeMeasured, placeEffect, placeToken, sideDetails, paintCaptured}) {
    this.canvas = canvas;
    this.context = canvas.getContext("2d");
    this.select = select;
    this.move = move;
    this.artChanged = artChanged;
    this.measured = measured;
    this.rangeMeasured = rangeMeasured;
    this.placeEffect = placeEffect;
    this.placeToken = placeToken;
    this.sideDetails = sideDetails;
    this.paintCaptured = paintCaptured;
    this.paintMode = null;
    this.paintSelection = [];
    this.effectOptions = null;
    this.hypothetical = null;
    this.ruler = [];
    this.rangeTokens = [];
    this.measureMode = null;
    this.hoverPoint = null;
    this.hoveredToken = null;
    this.artwork = new Map();
    this.grid = true;
    this.showTrails = true;
    this.movementPlan = null;
    this.targeting = null;
    this.side = false;
    this.snap = {token: false, region: false};
    this.pan = {x: 0, y: 0};
    this.zoom = 1;
    new ResizeObserver(() => this.draw()).observe(canvas);
    canvas.addEventListener("pointerdown", (event) => this.start(event));
    canvas.addEventListener("pointermove", (event) => this.drag(event));
    canvas.addEventListener("pointerleave", () => {
      this.hoverPoint = null;
      if (this.side || this.hoveredToken || this.measureMode === "burst") this.draw();
    });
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
    if (!this.state || this.state.encounter_id !== state.encounter_id ||
        this.state.arena.width_squares !== state.arena.width_squares ||
        this.state.arena.height_squares !== state.arena.height_squares) {
      this.clearRuler();
      this.rangeTokens = [];
      this.hoverPoint = null;
      this.pan = {x: 0, y: 0};
      this.zoom = 1;
    }
    this.state = state;
    this.elevationBounds = sideBounds(state);
    if (!state.tokens.some(({id}) => id === this.rangeTokens[0])) this.rangeTokens = [];
    else if (!state.tokens.some(({id}) => id === this.rangeTokens[1])) this.rangeTokens.length = 1;
    this.selected = selected;
    this.selectedTerrain = selectedTerrain;
    // Assets are served by their registered IDs. Undo can register an earlier asset again.
    for (const [id, image] of this.artwork) {
      if (!Object.hasOwn(state.assets, id) || image.failed) this.artwork.delete(id);
    }
    this.draw();
  }

  image(id) {
    if (!id || !this.state || !Object.hasOwn(this.state.assets, id)) return null;
    if (!this.artwork.has(id)) {
      const image = new Image();
      this.artwork.set(id, image);
      image.onload = () => { this.draw(); this.artChanged(); };
      image.onerror = () => { image.failed = true; this.artChanged(); };
      image.src = "./api/art?id=" + encodeURIComponent(id);
    }
    const image = this.artwork.get(id);
    return image.naturalWidth ? image : null;
  }

  view() {
    const {width_squares: columns, height_squares, feet_per_square: scale} = this.state.arena;
    const {bottom, top: upper} = this.side && this.hypothetical
      ? sideBounds({...this.state, effects: [...(this.state.effects ?? []), this.hypothetical]})
      : this.elevationBounds;
    const rows = this.side ? (upper - bottom) / scale : height_squares;
    const {clientWidth: width, clientHeight: height} = this.canvas;
    const fit = Math.min(Math.max(1, width - 54) / columns, Math.max(1, height - 54) / rows);
    const unit = this.zoom * fit;
    return {width, height, unit, left: (width - columns * unit) / 2 + this.pan.x,
      top: (height - rows * unit) / 2 + this.pan.y, columns, rows, upper};
  }

  fit() {
    this.pan = {x: 0, y: 0};
    this.zoom = 1;
    this.draw();
  }

  clearRuler() {
    if (this.pointer?.kind === "ruler") {
      const id = this.pointer.id;
      this.pointer = null;
      this.canvas.releasePointerCapture(id);
    }
    this.ruler = [];
    this.draw();
  }

  setMeasureMode(mode) {
    if (mode && !usesPathfinder(this.state) && !(mode === "range" && usesMystaria(this.state))) return false;
    if (this.pointer && this.pointer.kind !== "ruler") return false;
    this.measureMode = mode;
    this.rangeTokens = [];
    this.canvas.classList.toggle("measuring", Boolean(mode));
    this.clearRuler();
    return true;
  }

  effectsForView(view) {
    if (!usesPathfinder(this.state)) return [];
    const settings = this.effectOptions;
    const effects = (this.state.effects ?? []).map((effect) =>
      ({...(effect.id === settings?.id ? {x: effect.x, y: effect.y, ...settings} : effect),
        ...this.dragPosition("effect", effect.id)}));
    if (this.measureMode === "burst" && !this.pointer && this.hoverPoint && settings) {
      const origin = this.effectOrigin(this.hoverPoint, view);
      if (origin) effects.push({...settings, ...origin});
    }
    if (this.hypothetical) effects.push(this.hypothetical);
    return effects.filter(effect => effect.expires_at_round === undefined ||
      effect.expires_at_round > (this.state.combat.elapsed_rounds ?? 0));
  }

  effectOrigin(point, view) {
    if (!this.side) return burstOrigin(point, view);
    const {feet_per_square: scale} = this.state.arena;
    const {x, z} = sidePoint(point, view, scale);
    if (x < 0 || x > view.columns) return null;
    return {x: Math.round(x), y: Math.round(this.sideDepth),
      ...(this.effectOptions?.center_z_ft !== undefined && {center_z_ft: this.sideElevation(z)})};
  }

  sideElevation(z, snap = true) {
    const scale = this.state.arena.feet_per_square;
    const value = snap ? Math.round(z / scale) * scale : z;
    return clamp(Math.round(value * 1000) / 1000, -100000, 100000);
  }

  sideTarget(point, view) {
    const scale = this.state.arena.feet_per_square;
    const {x, z} = sidePoint(point, view, scale);
    const effect = this.effectsForView(view).findLast((item) => item.id &&
      Math.abs(item.x - x) * view.unit <= 9 && Math.abs((item.center_z_ft ?? 0) - z) * view.unit / scale <= 9);
    if (effect) return {kind: "effect", target: effect};
    const marker = sideMarkers(this.orderedTokens(), view, scale).findLast(({x, y, width, height}) =>
      Math.abs(point.x - x) <= Math.max(6, width / 2) && Math.abs(point.y - y) <= Math.max(6, height / 2));
    return marker ? {kind: "token", target: marker.token} : {};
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

  drawTargeting(ctx, preview, view) {
    const {left, top, unit} = view;
    const point = ([x,y]) => [left+x*unit, top+y*unit];
    ctx.save();
    ctx.strokeStyle = "#f5d36a";
    ctx.fillStyle = "#f5d36a30";
    ctx.lineWidth = 2;
    ctx.setLineDash([5,4]);
    const area = preview.area?.area;
    if (area) {
      ctx.beginPath();
      if (area.shape === "circle") {
        ctx.arc(...point(area.center), area.radius_ft/this.state.arena.feet_per_square*unit, 0, 2*Math.PI);
      } else if (area.shape === "rectangle") {
        const [x,y] = point(area.from), [r,b] = point(area.to);
        ctx.rect(x,y,r-x,b-y);
      } else {
        ctx.moveTo(...point(area.vertices[0]));
        for (const vertex of area.vertices.slice(1)) ctx.lineTo(...point(vertex));
        ctx.closePath();
      }
      ctx.fill("evenodd"); ctx.stroke();
    }
    if (preview.path) {
      ctx.beginPath();
      ctx.moveTo(...point(preview.path.start)); ctx.lineTo(...point(preview.path.end));
      ctx.stroke();
    }
    ctx.restore();
  }

  draw() {
    if (!this.state) return;
    const view = this.view();
    const {width, height} = view;
    const ratio = window.devicePixelRatio || 1;
    const pixels = [Math.round(width * ratio), Math.round(height * ratio)];
    if (this.canvas.width !== pixels[0] || this.canvas.height !== pixels[1]) {
      [this.canvas.width, this.canvas.height] = pixels;
    }
    const ctx = this.context;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    const arena = this.state.arena;
    const legacy = usesPathfinder(this.state);
    const targeting = !legacy && this.targeting?.revision === this.state.revision &&
      this.targeting.encounter_id === this.state.encounter_id ? this.targeting : null;
    const candidates = targeting?.area?.candidates ?? [];
    if (this.side) {
      const tokens = this.orderedTokens().map((token) => ({...token, ...this.dragPosition("token", token.id)}));
      const hovering = this.hoverPoint && !this.pointer && !this.measureMode ? this.sideTarget(this.hoverPoint, view).target : null;
      const source = tokens.find(({id}) => id === (this.pointer?.kind === "token" ? this.pointer.target.id : hovering?.id));
      const reach = legacy && source && source.kind !== "object" && !source.out_of_combat ? source : null;
      const effects = this.effectsForView(view);
      const reachable = new Set(), highlighted = new Set(candidates.map(item=>item.token_id));
      for (const token of tokens) {
        if (reach && reach.id !== token.id && rangeIsWithinReach(reach, measureRange(reach, token, arena), arena)) reachable.add(token.id);
        if (effects.some((effect) => effect.highlight_tokens !== false && touchesBurst(token, effect, arena.feet_per_square))) highlighted.add(token.id);
      }
      drawSideView(ctx, this.state, view, {image: (id) => this.image(id), grid: this.grid,
        tokens, selected: this.selected, effects, reach, reachable, highlighted,
        moves: this.showTrails ? this.state.movement ?? [] : []});
      this.drawMystariaMovement(view);
      this.sideDetails(tokens.find(({id}) => id === this.selected));
      this.drawDragMovement(view);
      return;
    }
    const [source, target] = this.rangeTokens.map((id) => this.state.tokens.find((token) => token.id === id));
    const hovered = this.hoverPoint && !this.pointer && this.measureMode !== "ruler" && this.measureMode !== "burst"
      ? this.tokenAt(this.hoverPoint, view) : null;
    this.hoveredToken = hovered?.id ?? null;
    const reachToken = legacy && !this.pointer ? source ?? hovered : null;
    const showReach = reachToken && reachToken.kind !== "object" && !reachToken.out_of_combat;
    const measurement = target ? (legacy ? measureRange(source, target, arena) : usesMystaria(this.state) ? measureBodyGeometry(source, target, arena) : null) : null;
    const sight = legacy && target ? sightStatus(source, target, this.state.terrain, arena.feet_per_square) : null;
    const reachElevation = measurement?.elevationFeet ?? 0;
    const reachableTokens = new Set();
    if (showReach) {
      for (const token of this.state.tokens) {
        if (token.id === reachToken.id) continue;
        const range = token === target ? measurement : measureRange(reachToken, token, arena);
        if (rangeIsWithinReach(reachToken, range, arena)) reachableTokens.add(token.id);
      }
    }
    const effects = this.effectsForView(view);
    const activeEffects = effects.filter((effect) => effect.highlight_tokens !== false);
    const highlightedTokens = new Set(candidates.map(item=>item.token_id));
    if (activeEffects.length) {
      for (const token of this.state.tokens) {
        const position = this.dragPosition("token", token.id);
        const footprint = position ? {...token, ...position} : token;
        if (activeEffects.some((effect) => touchesBurst(footprint, effect, arena.feet_per_square))) {
          highlightedTokens.add(token.id);
        }
      }
    }
    renderBoard(ctx, this.state, view, {
      image: (id) => this.image(id), grid: this.grid, tokens: this.orderedTokens(),
      selected: source?.id ?? this.selected ?? null, selectedTerrain: this.selectedTerrain ?? null,
      dragPosition: (kind, id) => this.dragPosition(kind, id),
      highlightedTokens, reachableTokens,
      drawOverlay: () => {
        if (targeting) this.drawTargeting(ctx, targeting, view);
        if(this.paintSelection.length){
          ctx.save();ctx.fillStyle="#f5d36a55";ctx.strokeStyle="#f5d36a";ctx.lineWidth=1;
          for(const [x,y] of this.paintSelection){
            ctx.fillRect(view.left+x*view.unit,view.top+y*view.unit,view.unit,view.unit);
            ctx.strokeRect(view.left+x*view.unit,view.top+y*view.unit,view.unit,view.unit);
          }
          ctx.restore();
        }
        if (this.showTrails) drawTrails(ctx, this.state.movement ?? [], view);
        if (showReach) drawReach(ctx, reachToken, arena, view, reachElevation);
        for (const effect of effects) {
          drawBurst(ctx, effect, arena, view, !effect.id || effect.id === this.effectOptions?.id);
        }
      },
    });
    if (showReach) {
      const position = {x: view.left + reachToken.x * view.unit,
        y: view.top + (reachToken.y - reachToken.footprint.h / 2) * view.unit};
      const distance = formatDistance(reachToken.reach_ft ?? DEFAULT_REACH_FT);
      const altitude = formatDistance((target ?? reachToken).absolute_z_ft ?? 0);
      drawMeasurementLabel(ctx, `${distance} reach at ${altitude}`, position, view, "#8ce2c3");
    }
    if (this.measureMode === "range") {
      if (sight) drawSight(ctx, sight, view);
      if (measurement) drawRuler(ctx, measurement, view, `${legacy ? "Projectile" : "Geometry"} ${formatDistance(measurement.spatialFeet)}`);
      const within = legacy && measurement && source.kind !== "object" && !source.out_of_combat
        ? rangeIsWithinReach(source, measurement, arena) : null;
      this.rangeMeasured(measurement, within, Boolean(source), source?.out_of_combat === true, sight?.label);
    } else if (legacy) {
      const measurement = measurePath(this.ruler, arena.feet_per_square);
      drawRuler(ctx, measurement, view);
      this.measured(measurement, this.ruler.length > 0);
    }
    this.drawMystariaMovement(view);
    this.drawDragMovement(view);
  }

  drawMystariaMovement(view) {
    if (!usesMystaria(this.state)) return;
    const scale = this.state.arena.feet_per_square;
    const event = this.state.mystaria_movement?.events.at(-1);
    if (event && this.showTrails) drawMovementPath(this.context, event.path, view, scale, this.side,
      event.kind === "paid" ? `${formatDistance(event.cost_ft)} spent` : event.kind, false);
    if (this.movementPlan?.points) drawMovementPath(this.context, this.movementPlan.points, view, scale, this.side,
      this.movementPlan.caption, true);
  }

  drawDragMovement(view) {
    const pointer = this.pointer;
    if (pointer?.kind !== "token" || !pointer.position || pointer.target.kind === "object") return;
    const {target, position} = pointer;
    const cost = usesPathfinder(this.state) ? dragMovement(target, position, this.state) : null;
    const x = view.left + position.x * view.unit;
    const y = this.side
      ? view.top + (view.upper - position.absolute_z_ft) / this.state.arena.feet_per_square * view.unit
      : view.top + position.y * view.unit;
    drawMeasurementLabel(this.context, cost ? movementText(cost) : "Position correction", {x, y}, view);
  }

  orderedTokens() {
    const tokens = this.state.tokens.filter((token) => token.id !== this.selected);
    const selected = this.state.tokens.find((token) => token.id === this.selected);
    if (selected) tokens.push(selected);
    return tokens;
  }

  point(event) {
    const bounds = this.canvas.getBoundingClientRect();
    return {x: event.clientX - bounds.left, y: event.clientY - bounds.top};
  }

  dragPosition(kind, id) {
    return this.pointer?.kind === kind && this.pointer.target.id === id ? this.pointer.position : null;
  }

  tokenAt(start, view) {
    return this.orderedTokens().findLast((item) =>
      Math.abs(start.x - (view.left + item.x * view.unit)) <= Math.max(8, item.footprint.w * view.unit / 2) &&
      Math.abs(start.y - (view.top + item.y * view.unit)) <= Math.max(8, item.footprint.h * view.unit / 2));
  }

  targetAt(start, view) {
    const token = this.tokenAt(start, view);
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

  chooseRangeToken(id) {
    if (this.measureMode !== "range") return;
    if (!id) this.rangeTokens = [];
    else if (this.rangeTokens.length === 1 && this.rangeTokens[0] !== id) this.rangeTokens.push(id);
    else this.rangeTokens = [id];
    this.draw();
  }

  start(event) {
    if (!this.state || this.pointer || event.button !== 0) return;
    const start = this.point(event);
    const view = this.view();
    if (this.paintMode && !this.side && !event.altKey && usesMystaria(this.state)) {
      const cell=gridCell(start,view);if(!cell)return;
      this.pointer={id:event.pointerId,kind:"paint",view,first:cell,last:cell,
        mode:this.paintMode,revision:this.state.revision,cells:new Map([[cell.join(","),cell]]),overflow:false};
      this.paintSelection=[cell];this.canvas.setPointerCapture(event.pointerId);this.draw();return;
    }
    if (this.side && this.placeTokenKind && !event.altKey) {
      const {x, z} = sidePoint(start, view, this.state.arena.feet_per_square);
      if (x >= 0 && x <= view.columns) {
        this.placeToken(this.placeTokenKind, {x: clamp(Math.floor(x) + .5, .5, view.columns - .5),
          y: clamp(this.sideDepth, .5, this.state.arena.height_squares - .5), absolute_z_ft: this.sideElevation(z)});
      }
      return;
    }
    if (this.measureMode === "burst" && !event.altKey) {
      const origin = this.effectOrigin(start, view);
      if (origin) this.placeEffect(origin);
      return;
    }
    if (this.measureMode === "ruler" && !event.altKey) {
      const point = rulerPoint(start, view);
      if (!point) return;
      const base = event.shiftKey && this.ruler.length ? this.ruler : [point];
      this.pointer = {id: event.pointerId, kind: "ruler", view, base, previous: this.ruler};
      this.ruler = [...base, point];
      this.canvas.setPointerCapture(event.pointerId);
      this.draw();
      return;
    }
    if (this.measureMode === "range" && !event.altKey) {
      this.chooseRangeToken(this.tokenAt(start, view)?.id);
      return;
    }
    const {kind, target} = event.altKey ? {} : this.side ? this.sideTarget(start, view) : this.targetAt(start, view);
    if (target && kind !== "effect") this.select(kind, target.id);
    this.pointer = {id: event.pointerId, start, pan: {...this.pan}, kind, target, view,
      revision: this.state.revision, position: null};
    this.canvas.setPointerCapture(event.pointerId);
    if (this.hoveredToken || this.side) this.draw();
  }

  drag(event) {
    const pointer = this.pointer;
    if (!pointer) {
      if (!this.state || this.measureMode === "ruler" || event.pointerType === "touch") return;
      this.hoverPoint = this.point(event);
      if (this.side || this.measureMode === "burst") {
        this.draw();
        return;
      }
      const hovered = this.tokenAt(this.hoverPoint, this.view())?.id ?? null;
      if (hovered !== this.hoveredToken) this.draw();
      return;
    }
    if (pointer.id !== event.pointerId) return;
    if(pointer.kind==="paint"){
      this.collectPaint(pointer,this.point(event));this.draw();return;
    }
    if (pointer.kind === "ruler") {
      this.ruler = [...pointer.base, rulerPoint(this.point(event), pointer.view, true)];
      this.draw();
      return;
    }
    const point = this.point(event), dx = point.x - pointer.start.x, dy = point.y - pointer.start.y;
    if (!pointer.active && Math.hypot(dx, dy) < 3) return;
    pointer.active = true;
    this.canvas.classList.add("dragging");
    if (pointer.target && this.side) {
      const {kind, target, view} = pointer;
      const scale = this.state.arena.feet_per_square;
      if (kind === "effect") {
        pointer.position = {x: clamp(Math.round(target.x + dx / view.unit), 0, view.columns),
          ...(target.center_z_ft !== undefined && {center_z_ft: dy === 0 ? target.center_z_ft
            : this.sideElevation(target.center_z_ft - dy / view.unit * scale)})};
      } else {
        const x = dx === 0 ? target.x
          : placeAxis(target.x, dx / view.unit, target.footprint.w, view.columns, true, this.snap.token);
        const absolute_z_ft = dy === 0 ? target.absolute_z_ft
          : this.sideElevation(target.absolute_z_ft - dy / view.unit * scale, this.snap.token);
        const support = !usesPathfinder(this.state) || x === target.x && absolute_z_ft === target.absolute_z_ft ? target.support
          : sideSupport({...target, x, absolute_z_ft}, this.state.terrain);
        pointer.position = {x, y: target.y, absolute_z_ft, support};
      }
    } else if (pointer.target) {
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

  collectPaint(pointer,point){
    const cell=gridCell(point,pointer.view);if(!cell)return;
    if(pointer.mode==="rectangle"){
      const cells=fillRectangle(pointer.first,cell);
      pointer.overflow=!cells;this.paintSelection=cells??[];
    }else if(!pointer.overflow){
      const cells=brushLine(pointer.last,cell);
      if(!cells){pointer.overflow=true;this.paintSelection=[];return;}
      for(const tile of cells)pointer.cells.set(tile.join(","),tile);
      pointer.overflow=pointer.cells.size>MAX_PAINT_TILES;
      this.paintSelection=pointer.overflow?[]:[...pointer.cells.values()];
    }
    pointer.last=cell;
  }

  end(event, commit) {
    const pointer = this.pointer;
    if (!pointer || pointer.id !== event.pointerId) return;
    this.pointer = null;
    if(pointer.kind==="paint"){
      if(commit)this.collectPaint(pointer,this.point(event));
      if(!commit||pointer.overflow)this.paintSelection=[];
      const captured=commit&&!pointer.overflow?[...this.paintSelection]:[];
      this.paintMode=null;
      this.paintCaptured?.(captured,pointer.revision,pointer.overflow);
      this.draw();return;
    }
    if (pointer.kind === "ruler") {
      if (commit) {
        const point = rulerPoint(this.point(event), pointer.view, true);
        const previous = pointer.base.at(-1);
        this.ruler = previous.x === point.x && previous.y === point.y ? pointer.base : [...pointer.base, point];
      } else {
        this.ruler = pointer.previous;
      }
      this.draw();
      return;
    }
    this.canvas.classList.remove("dragging");
    this.hoverPoint = commit && event.pointerType !== "touch" ? this.point(event) : null;
    if (!commit && !pointer.target) this.pan = pointer.pan;
    const {position, target, kind, revision} = pointer;
    if (commit && position && Object.entries(position).some(([field, value]) => value !== target[field])) {
      this.move(kind, target, position, revision);
    }
    this.draw();
  }
}
