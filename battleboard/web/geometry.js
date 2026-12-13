// Physical geometry only. Keep parity with battleboard.geometry; no rule cost.
export function measureBodyGeometry(source, target, arena) {
  const scale = arena.feet_per_square;
  const dx = Math.abs(target.x - source.x) * scale;
  const dy = Math.abs(target.y - source.y) * scale;
  const dz = target.absolute_z_ft - source.absolute_z_ft;
  const sumX = scale * (source.footprint.w + target.footprint.w) / 2;
  const sumY = scale * (source.footprint.h + target.footprint.h) / 2;
  const horizontalGap = Math.hypot(Math.max(0, dx - sumX), Math.max(0, dy - sumY));
  let bodyGap = null, overlap = null;
  if (source.height_ft != null && target.height_ft != null) {
    const s = source.absolute_z_ft, t = target.absolute_z_ft;
    bodyGap = Math.hypot(horizontalGap, Math.max(0, t - s - source.height_ft, s - t - target.height_ft));
    overlap = dx < sumX && dy < sumY && Math.min(s + source.height_ft, t + target.height_ft) > Math.max(s, t);
  }
  return {measurement: "geometric_only", feet: Math.hypot(dx, dy), elevationFeet: dz,
    spatialFeet: Math.hypot(dx, dy, dz), horizontalGapFeet: horizontalGap, bodyGapFeet: bodyGap, bodyOverlap: overlap,
    segments: [{from: {x: source.x, y: source.y}, to: {x: target.x, y: target.y}}]};
}

export function isWater(region) {
  return ["shallow_water", "deep_water"].includes(region.terrain_properties?.category);
}

export function waterBed(region) {
  const depth = region.terrain_properties?.water_depth_ft;
  return isWater(region) && depth != null ? region.elevation_ft - depth : null;
}

export const terrainColors = Object.freeze({
  ordinary: "#879775", stone: "#92989b", dirt: "#967653", sand: "#d0b87b", grass: "#6da563",
  mud: "#765a46", shallow_water: "#50a6bd", deep_water: "#377bac", ice: "#9eced8", lava: "#d36639",
  rubble: "#8c8479", dense_vegetation: "#456e43", smoke: "#a1a5a9", darkness: "#4c475e",
  wall: "#858993", pit: "#544842", cliff: "#a08164", platform: "#a19477", bridge: "#b49a70",
  stairs: "#c0b6a0", door: "#a77d4e", hazardous_surface: "#c87563",
});
