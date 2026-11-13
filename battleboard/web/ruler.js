// PF1e Core Rulebook, Combat, Measuring Distance.
// Diagonal parity belongs to the entire route, including turns and straight legs.
const distanceFormat = new Intl.NumberFormat(undefined, {maximumFractionDigits: 3});

export function movementSquares(straight, diagonals) {
  return straight + diagonals + Math.floor(diagonals / 2);
}

export function spatialDistance(dx, dy, elevation, scale) {
  const verticalSquares = Math.abs(elevation) / scale;
  const whole = Math.floor(verticalSquares);
  const fraction = verticalSquares - whole;

  // A step along two or three axes is one diagonal under the Battleboard grid rule.
  const gridCost = (dz) => {
    const [longest, middle] = [dx, dy, dz].sort((a, b) => b - a);
    return movementSquares(longest - middle, middle);
  };
  const lower = gridCost(whole);
  if (fraction === 0) return lower * scale;
  return (lower + fraction * (gridCost(whole + 1) - lower)) * scale;
}

export function measurePath(points, feetPerSquare) {
  let diagonals = 0, straight = 0, squares = 0;
  const segments = [];
  for (let index = 1; index < points.length; index++) {
    const from = points[index - 1], to = points[index];
    const dx = Math.abs(to.x - from.x), dy = Math.abs(to.y - from.y);
    const diagonalSteps = Math.min(dx, dy);
    diagonals += diagonalSteps;
    straight += Math.max(dx, dy) - diagonalSteps;
    const total = movementSquares(straight, diagonals);
    segments.push({from, to, feet: (total - squares) * feetPerSquare, totalFeet: total * feetPerSquare});
    squares = total;
  }
  return {squares, feet: squares * feetPerSquare, diagonals, straight, segments};
}

export function rulerPoint(point, view, clampToBoard = false) {
  const x = Math.floor((point.x - view.left) / view.unit);
  const y = Math.floor((point.y - view.top) / view.unit);
  if (!clampToBoard && (x < 0 || x >= view.columns || y < 0 || y >= view.rows)) return null;
  return {x: Math.max(0, Math.min(view.columns - 1, x)) + .5,
    y: Math.max(0, Math.min(view.rows - 1, y)) + .5};
}

export function formatDistance(feet) {
  return distanceFormat.format(feet) + " ft";
}

export function drawMeasurementLabel(ctx, label, point, view, color = "#ffe0a7") {
  ctx.save();
  ctx.font = "600 13px 'Instrument Sans', 'Segoe UI', sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  const width = ctx.measureText(label).width + 14;
  const x = Math.max(width / 2 + 3, Math.min(view.width - width / 2 - 3, point.x));
  const y = Math.max(14, Math.min(view.height - 14, point.y - 19));
  ctx.fillStyle = "#101b20f5";
  ctx.fillRect(x - width / 2, y - 11, width, 22);
  ctx.fillStyle = color;
  ctx.fillText(label, x, y);
  ctx.restore();
}

export function drawRuler(ctx, measurement, view, rangeLabel) {
  if (!measurement.segments.length) return;
  const pixel = (point) => ({x: view.left + point.x * view.unit, y: view.top + point.y * view.unit});
  ctx.save();
  ctx.strokeStyle = "#ffe0a7";
  ctx.lineWidth = 3;
  ctx.lineJoin = "round";
  ctx.setLineDash([7, 4]);
  ctx.beginPath();
  const start = pixel(measurement.segments[0].from);
  ctx.moveTo(start.x, start.y);
  for (const {to} of measurement.segments) {
    const point = pixel(to);
    ctx.lineTo(point.x, point.y);
  }
  ctx.stroke();
  ctx.setLineDash([]);
  const points = [measurement.segments[0].from, ...measurement.segments.map(({to}) => to)];
  for (const point of points) {
    const position = pixel(point);
    ctx.beginPath();
    ctx.arc(position.x, position.y, 4, 0, Math.PI * 2);
    ctx.fillStyle = "#ffe0a7";
    ctx.fill();
  }
  if (rangeLabel) {
    const {from, to} = measurement.segments[0];
    drawMeasurementLabel(ctx, rangeLabel, pixel({x: (from.x + to.x) / 2, y: (from.y + to.y) / 2}), view);
  } else {
    for (const {to, totalFeet} of measurement.segments) {
      drawMeasurementLabel(ctx, formatDistance(totalFeet), pixel(to), view);
    }
  }
  ctx.restore();
}
