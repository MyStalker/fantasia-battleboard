import {exceptionBadges} from "./exception-status.js";
const paths = {
  poison: "M12 2C9 7 4 12 4 16a8 8 0 0016 0c0-4-5-9-8-14z",
  prone: "M3 6h4v13H3z M9 7l5 2v3l6-1c2 0 3 2 2 4l-1 4H9z",
  entangled: "M10 2h4v5l5 3 3 6-2 1-3-5-3-1 1 5 3 4-2 2-4-5-1-5-3 2-2 5-3 2-1-2 2-2 2-5 4-4z",
  grappled: "M9 5l3-3a6 6 0 018 8l-4 4-2-2 4-4a3 3 0 00-4-4l-3 3z M8 10l2 2-4 4a3 3 0 004 4l3-3 2 2-3 3a6 6 0 01-8-8z M8 14l6-6 2 2-6 6z",
  frightened: "M3 11a9 9 0 1118 0c0 4-2 6-5 7v4h-3v-3h-2v3H8v-4c-3-1-5-3-5-7z M6 11a2.5 2.5 0 105 0z M13 11a2.5 2.5 0 105 0z M10 16h4l-2-3z",
  blinded: "M1 12Q6 4 12 4q3 0 5 1l-2 2Q9 5 4 12l3 3-2 2z M23 12q-5 8-11 8l-4-1 2-2q5 2 10-5l-3-3 2-2z M3 20L20 3l2 2L5 22z",
  stealth: "M3 12a9 9 0 1118 0v3q0 7-9 8-9-1-9-8z M5 11q7-3 14 0v4q-7 4-14 0z M6 12l5 1-2 2z M18 12l-5 1 2 2z",
  sparkle: "M9 1l2 7 7 2-7 2-2 7-2-7-7-2 7-2z M19 12l1 4 4 1-4 1-1 4-1-4-4-1 4-1z",
  wave: "M1 13c9-12 13 7 22-4v5c-9 12-13-7-22 4z",
  anchor: "M12 1a4 4 0 012 7v3h5v2h-5v7q4-1 5-4l-2-1 5-2v6l-2-1q-3 5-8 5t-8-5l-2 1v-6l5 2-2 1q1 3 5 4v-7H5v-2h5V8a4 4 0 012-7z M12 3a1.5 1.5 0 100 3 1.5 1.5 0 000-3z",
};
const aliases = {poisoned: "poison", sneaking: "stealth"};
const glyphs = new Map();

export function conditionIcon(condition) {
  const name = (typeof condition === "string" ? condition : condition.name).trim().toLowerCase();
  return condition.icon ?? (Object.hasOwn(aliases, name) ? aliases[name] : Object.hasOwn(paths, name) ? name : "sparkle");
}

export function conditionBadges(conditions = [], elapsed = 0) {
  return conditions.flatMap(condition => {
    const name = typeof condition === "string" ? condition : condition.name;
    const count = condition.expires_at_round === undefined ? null : condition.expires_at_round - elapsed;
    return count !== null && count <= 0 ? [] : [{
      name, icon: conditionIcon(condition),
      ...(condition.show_countdown !== false && count !== null && {count}),
    }];
  });
}

export function tokenConditions(token) {
  const conditions = token.conditions ?? [];
  return [...conditions, ...exceptionBadges(token), ...(token.mystaria_statuses??[]).filter(t => t.severity).map(t => ({
    name: t.advanced_effect?.deafened ? "Deafened" : `${t.name} ${t.severity === 1 ? "I" : "II"}`, icon: "sparkle",
  }))];
}

export function drawConditionIcon(ctx, icon, x, y, size) {
  if (!glyphs.has(icon)) glyphs.set(icon, new Path2D(paths[icon] ?? paths.sparkle));
  ctx.save();
  ctx.translate(x, y);
  ctx.scale(size / 24, size / 24);
  ctx.fillStyle = "#eaf5f1";
  ctx.fill(glyphs.get(icon), "evenodd");
  ctx.restore();
}

export function badgeWidth(ctx, badge) {
  return 18 + (badge.count == null ? 0 : 3 + Math.ceil(ctx.measureText(String(badge.count)).width));
}

export function drawConditionBadge(ctx, badge, x, y) {
  const width = badgeWidth(ctx, badge);
  ctx.fillStyle = "#26383f";
  ctx.fillRect(x, y, width, 16);
  drawConditionIcon(ctx, conditionIcon(badge), x + 3, y + 2, 12);
  if (badge.count != null) {
    ctx.fillStyle = "#eaf5f1";
    ctx.fillText(String(badge.count), x + 17, y + 8);
  }
}

export function drawMapConditions(ctx, conditions, elapsed, center, top, width) {
  const badges = conditionBadges(conditions, elapsed);
  if (!badges.length) return;
  ctx.save();
  ctx.font = "10px Segoe UI, sans-serif";
  ctx.textAlign = "left";
  ctx.textBaseline = "middle";
  const total = badges.reduce((sum, badge) => sum + badgeWidth(ctx, badge) + 3, -3);
  const left = Math.max(3, Math.min(width - total - 3, center - total / 2));
  let x = left;
  for (const badge of badges) {
    const size = badgeWidth(ctx, badge);
    if (x > left && x + size > width - 3) {
      x = left;
      top += 19;
    }
    drawConditionBadge(ctx, badge, x, top);
    x += size + 3;
  }
  ctx.restore();
}
