# Pathfinder 1e Tactical Rules Boundary

**Status:** Design targets only; implementation absent. User's approved house rules supersede defaults when documented.

## Movement and distance
Default 5 ft/square. Pathfinder 1e diagonal movement typically alternates 5 ft and 10 ft for successive diagonal squares; implement it as a tested, configurable measurement policy. Differentiate movement cost (terrain and diagonal increments) from Euclidean 3D physical distance. Do not silently replace all distances with a single metric.

## Character footprints
Grid-occupied token size, reach, center coordinate, terrain collision and elevated positions are separate concepts. Large+ tokens occupy multiple squares. Reach is not inferred solely from portrait diameter.

## Altitude
Store ground elevation in world coordinates and token absolute altitude z_ft. Display height above the local surface as a derived view. Support fliers, balconies, bridges and overlapping X/Y positions at different Z values. 3D line segments may be calculated for range display; exact rules treatment must be separately approved and tested.

## Effects
Provide circles, cones, lines, bursts and persistent areas, with optional level/height constraints. Display attack reach, cover and line-of-sight. Avoid claiming exact resolution without an approved algorithm. The DM resolves attacks, spells, Fly checks, and conditions.

## Testing fixtures
Alternating 5/10 diagonals, straight lines, Large token footprint, 20-ft balcony, airborne token at 30-ft absolute altitude, overhead overlap at distinct Z, moving along elevated terrain, and AoE passing over/under a target.
