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
