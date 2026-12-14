# Mystaria tile brush and fill

The existing rectangle/circle terrain editor remains. On the overhead DM
map, select or create a saved region with the exact desired properties,
then open Terrain → Tile brush / fill. Enter a stable named layer ID (for
example `ground` or `hazards`), choose Paint or Erase, and capture a stroke
or rectangular fill. Drag to preview the selected grid cells; Alt-drag pans.
Apply the highlighted selection after review, or cancel/Esc. A stale revision
invalidates the selection. The grid is an editing aid and does not impose a
Pathfinder movement metric.

Paint copies the selected saved template's elevation, color, explicit
Mystaria terrain properties, optional physical extent and visibility.
The preview states the category and whether the resulting cells are shared.
A painted cell belongs to exactly one named layer and one grid coordinate.
Repainting the same layer/cell keeps its ID and replaces that cell's
properties. Erasing removes only cells belonging to the named layer;
unrelated manual rectangles, circles, other paint layers, and temporary
battlefield zones remain untouched. Named layers can overlap, including at
different elevations if created on different layers. Select a painted cell
in the terrain inspector for exact property review/edit; its coordinate
and dimensions are fixed. Move it by erase/paint, not ordinary region drag.

The editor limits paint/fill to 1000 cells and retains the existing
1000-region encounter terrain cap. For large uniform areas, use an ordinary
rectangle instead. Each approved paint or erase is a single validated
revision/undo operation; exact source template properties remain visible in
the full DM state. No automatic terrain costs or hazards are invented.
Older Mystaria saves require no migration; newer painted-cell metadata is
not readable by older versions. PF1e terrain remains unchanged.

## Authenticated edit operation

```json
{"type":"paint_mystaria_tiles","layer_id":"ground","action":"paint","rectangle":{"left":1,"top":1,"right":4,"bottom":3},"brush":{"elevation_ft":0,"terrain_properties":{"category":"mud","movement_cost_multiplier":2},"color":"#857354","visibility":{"terrain":"dm"}}}
```

Rectangular right/bottom bounds are exclusive. Alternatively supply
`tiles:[[column,row],...]` instead of rectangle. For erase, omit brush.
The named layer, coordinates and complete brush are validated; use the
existing authenticated `edit_encounter` exact preview/digest and DM approval.
The full-save journal and undo record the change. Player projection uses
existing terrain allowlisting and omits layer IDs; the previously deferred
legacy recovery metadata audit is unchanged.

Acceptance: synthetic repaint keeps IDs, overlapping layers and existing
regions survive erasure, fill, bounds and duplicate-cell validation,
save/reload/undo, remote digest requirement, PF rejection, brush line and
rectangular cell selection under pan/zoom.

Combined synthetic encounter test also exercises reviewed import, authenticated
bridge and offline editor paint/zone, smoke preview, approved NPC prefix,
player-prepared reaction hold and adjudicated resolution, zone expiration,
ending initiative, two verified handoffs, journal coverage and reload.
All fixtures are synthetic; no live encounter or source sheet changed.

Verification: 180 Python and 49 JavaScript tests pass; all browser modules pass syntax checks and HTML IDs are unique.
