// Display/input helpers, not the authoritative movement calculator.
export function activeMovement(state) {
  const combat = state?.combat;
  if (!combat || combat.round == null || !combat.turn_token_id) return null;
  return state.mystaria_movement?.turns.find(turn =>
    turn.round === combat.round && turn.token_id === combat.turn_token_id) ?? null;
}

export function parseWaypoints(text) {
  const lines = text.trim().split(/\n/).filter(line => line.trim());
  if (!lines.length || lines.length > 32) throw new Error("Enter 1–32 waypoints: X, Y, Z in each line.");
  return lines.map((line, i) => {
    const pieces = line.split(",").map(value => value.trim());
    if (pieces.length !== 3 || pieces.some(value => !value || !Number.isFinite(Number(value))))
      throw new Error(`Waypoint ${i+1}: enter three finite coordinates, X, Y, Z.`);
    return {x:Number(pieces[0]), y:Number(pieces[1]), z_ft:Number(pieces[2])};
  });
}

export function geometricLength(points, scale) {
  return points.slice(1).reduce((sum, point, i) => {
    const from = points[i];
    return sum + Math.hypot((point.x - from.x) * scale, (point.y - from.y) * scale, point.z_ft - from.z_ft);
  }, 0);
}

export function drawMovementPath(ctx, points, view, scale, side, caption, preview = false) {
  if (!points || points.length < 2) return;
  const pixel = point => ({x: view.left + point.x * view.unit,
    y: side ? view.top + (view.upper - point.z_ft) / scale * view.unit : view.top + point.y * view.unit});
  ctx.save();
  ctx.strokeStyle = preview ? "#ffe0a7" : "#8ce2c3"; ctx.fillStyle = ctx.strokeStyle;
  ctx.setLineDash([6,4]); ctx.lineWidth = 2.5;
  const first = pixel(points[0]);
  ctx.beginPath(); ctx.moveTo(first.x, first.y);
  for (const point of points.slice(1)) { const p = pixel(point); ctx.lineTo(p.x,p.y); }
  ctx.stroke(); ctx.setLineDash([]);
  for (const point of points) { const p=pixel(point); ctx.beginPath(); ctx.arc(p.x,p.y,3,0,Math.PI*2);ctx.fill(); }
  const end=pixel(points.at(-1));
  ctx.font="600 12px Segoe UI, sans-serif";
  const label = caption;
  const width=ctx.measureText(label).width+12;
  const x=Math.max(2,Math.min(view.width-width-2,end.x-width/2)), y=Math.max(2,Math.min(view.height-22,end.y-24));
  ctx.fillStyle="#101b20ee"; ctx.fillRect(x,y,width,20);
  ctx.fillStyle=preview?"#ffe0a7":"#8ce2c3"; ctx.fillText(label,x+6,y+14);
  ctx.restore();
}

// Private report text. Configured geometry never grants a legal action.
export function describeTraversal(m, formatDistance) {
  const lines = [`${formatDistance(m.geometric_ft)} geometry · ${m.teleport_destination_only ? "teleport destination only" : "swept footprint"}`];
  if (m.configured_walk_cost_ft != null) lines.push(`Configured planar cost: ${formatDistance(m.configured_walk_cost_ft)} (only under the layered table ruling)`);
  for (const c of m.terrain_contacts) lines.push(`${c.terrain_id ?? c.zone_id} · ${c.medium_phase ?? c.category} · ${[...new Set(c.segments.map(s=>s.contact))].join(", ")}${c.movement_cost_multiplier != null ? " · ×"+c.movement_cost_multiplier : ""}`);
  for (const w of m.water_positions) {
    const describe = p => p ? `${p.relation.replaceAll("_"," ")} · surface ${p.surface_ft} ft · bed ${p.bed_ft ?? "unknown"}${p.entire_footprint_in_water_region ? "" : " · partial footprint"}` : "outside region";
    lines.push(`${w.terrain_id ?? w.zone_id}: ${describe(w.start)} → ${describe(w.destination)}`);
  }
  for (const c of m.body_contacts) lines.push(`Body ${c.token_id} · ${[...new Set(c.segments.map(s=>s.contact))].join(", ")}`);
  for (const c of m.configured_restrictions) lines.push("Configured restriction: "+c);
  for (const c of m.review_required) lines.push("DM review: "+c);
  for (const c of m.exposure_review_required ?? []) lines.push("Exposure review: "+c);
  lines.push("Geometry only; verify support, abilities, actual control, reactions and legality.");
  return lines.join("\n");
}
