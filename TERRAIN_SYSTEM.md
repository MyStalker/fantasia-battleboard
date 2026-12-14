# Terrain and 3D design

## Implemented Stage 2a — December 13

- Mystaria v2 terrain retains existing rectangle/circle region editing and
  supports categories ordinary, stone, dirt, sand, grass, mud, shallow/deep
  water, ice, lava, rubble, dense vegetation, smoke, darkness, wall, pit,
  cliff, platform, bridge, stairs, door, hazardous surface. Category is visual
  only, with a distinct palette; it is not a newly approved rules table.
- Optional `terrain_properties` stores `category`, `water_depth_ft`,
  `movement_cost_multiplier`, nullable `traversable`, `blocks_sight`,
  `blocks_effect`, cover/hazard notes, and required movement modes. Unknown
  means absent or null; nothing is applied automatically. Water categories
  use region `elevation_ft` as the water surface and bed = surface minus
  explicit depth. Unknown depth has no fabricated bed. Optional `height_ft`
  for other Mystic regions is physical extent above elevation. Existing
  stage-1 Mystic regions remain loadable; PF schemas reject the new fields.
- Token support adds wading, water_surface, swimming, submerged and climbing
  in Mystaria only. DM explicitly sets support; a side-view position correction
  does not infer flight/swimming mode. Top-down map and projected side view show
  water surface and known bed. Overlapping XY positions are allowed; vertical
  volume geometry is distinct. Geometry does not yet enforce occupancy or
  collision. Visual fallback token height is not a rules input.
- Range tool in Mystaria mode is now **Distance (geometry)**; backend
  `measure_range` and JS preview provide matching physical center/base and
  footprint distances, signed base elevation, and body gap/overlap when both
  heights are specified. No Pathfinder rounding; body values stay unknown
  when a height is missing; both legal reach and movement cost remain null.
  This is physical measurement only, not approval of Euclidean movement rules.
- Water depth, properties and supports validate, persist through save/undo and
  recovery; PF regression fixtures pass. Stage 2a does not modify player
  filtering. Existing common region color can still render in the old export.
  Side view is a projection, not a sliced view; water volume collision,
  brush/erase/fill, inspected tile layers, effects, hazards and paid movement
  are subsequent increments.

Stage 2b now previews ordered paths against conservative candidate terrain boxes and stores DM-adjudicated movement costs; see [MOVEMENT_SYSTEM.md](MOVEMENT_SYSTEM.md). This is not automated collision, legal reach, traversal, cover or condition resolution. Stage 5c adds separate temporary volumes ([BATTLEFIELD_ZONES.md](BATTLEFIELD_ZONES.md)); Stage 5d adds named tile-layer brush, rectangular fill, erase and selection/inspection ([TERRAIN_PAINT.md](TERRAIN_PAINT.md)). Contiguous flood-fill is a possible later editor convenience.

## Planned expansion

Preserve X/Y grid-square centers, absolute Z feet, footprint W/D and body height.
Shared geometry uses world feet; do not move tokens when artwork, pan or zoom
changes. Terrain regions and sparse painted tiles coexist. An editable region
has stable ID, horizontal shape/mask, surface elevations, vertical solid interval
or fluid interval, traversal/visibility/line-of-effect/cover properties, required
movement modes, optional hazard reference, independent DM/player visibility.
Layers can overlap: ground, raised platform, water surface/bed, transient clouds
and walls. Define explicit precedence per property; never use highest elevation
alone to determine support. Solid collision uses body volume, not XY overlap.
Smoke, darkness and water are not automatically solid. Separate terrain
(persistent) from timed/attached effects (source, clocks, affected tiles/volumes).

Editor categories proposed by Stalker: ordinary, stone, dirt, sand, grass, mud,
shallow/deep water, ice, lava, rubble, vegetation, smoke, darkness, walls, pits,
cliffs, platforms, bridges, stairs, doors, hazardous surfaces. Starting palette
is visual and properties are DM-configurable, not rule presets until qualified.
Brush, erase, flood fill, selection/inspect, bulk reversible batch; map opacity,
pattern and color controls ensure artwork remains readable. Obstruction, movement
cost, hazards and cover independently configured. Secret terrain excluded from
player projection and movement/targeting overlays if they would leak it.

Water: store bed and surface depths by tile/region, distinct support or immersion
state (ground, supported platform, water surface, swimming, submerged, air).
Validate actual body vertical interval, not just token base. Same XY is allowed
when vertical volumes do not collide. Side view/slice selector displays selected
vertical layer. Manually annotate breath remaining, aquatic capability, unknown
penalties and environmental consequences. Separate geometric horizontal/vertical/
3D distances from rule-specific reach and movement costs.

Path preview: ordered waypoints/modes, costs by segment, actual footprint
clearance, obstacles, transitions and controlled tiles, remaining allowance,
unresolved rule/reaction boundaries, manual correction vs spent movement vs
forced displacement/teleportation. A paid move uses approved action/movement
budget and revalidates against current revision. Manual corrections do not spend
allowance. Double Dash ignores first qualifying retreat tile only; no bypass
of solid/body/wall or binding constraints. Do not finalize diagonal/step or
swim/climb policies from PF or simulation. Suggested design question: continuous
Euclidean measurement vs grid-based distances; until ruled, show geometric
distances and accept DM-adjudicated expenditure explicitly.

Test synthetic layered platform over deep water, flyer over same XY, actual
submerged obstacle and footprint overlap; movement across mixed terrain,
disjoint higher layers, stair/door toggles, no secret overlays; line/cone/circle/
rectangle/custom volume and moving zones; smoke distinct tiles and endpoints.
No automatic new terrain consequences without ruling.

Stage 5g implements exact swept rectangular footprints against rectangles and disks, layered water and body contact preview, configured obstruction evidence and optional table-approved surface costs. See [LAYERED_TRAVERSAL.md](LAYERED_TRAVERSAL.md). Aquatic rules, legal targeting, support and control remain DM adjudicated.

Stage 5h adds managed fire/ash/water/ice/steam/smoke tiles, reviewed conversion
and cooling, round fire production, double-cost actual ash surfaces and eligible
Burning exposure. See [FIRE_AND_ASH.md](FIRE_AND_ASH.md).
