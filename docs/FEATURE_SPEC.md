# Feature Specification

**Status:** Approved long-term scope; no implementation is implied. User is sole DM and controls gameplay outcomes.

## Battlefield
Resizable arena width/height and adjustable 5-ft default grid scale; replaceable backgrounds without shifting logical coordinates; zoom/pan; independently editable terrain and object layers; walls, platforms, elevations, obstacles, difficult terrain, hazards, and public vs DM-only map elements.

## Tokens and portraits
Uploaded artwork is a first-class feature: non-destructive crop, position, zoom, and independent original assets. Tokens support stable IDs, initials/symbol fallback, name and size/footprint, dragging and exact coordinate editing, health bars, HP/max HP, AC, initiative, conditions, notes, configurable player-visible fields, and altitude badges.

## Tactical display
Pathfinder 1e alternating diagonal movement, reach and range, line-of-sight/cover visualization, trail annotations, circles/cones/lines/bursts and persistent spell effects. Absolute altitude, terrain height and height above local ground; top-down and vertical side view, including 3D distance calculations. Initiative order and round-based condition durations. Official rules, house rules and approximations must be distinguished.

## State and operations
Authoritative versioned JSON encounter state, separate image assets, load/save and portable encounter bundles, undo/redo, round snapshots, recovery, stable IDs and optimistic revision checks. Manual editor and AI commands share validation.

## Sharing
Player-safe preview and one-click high-resolution PNG, mobile-readability, optional legend/crop, movement arrows and spell overlays. No live web client required. Unknown visibility defaults private, including token portraits/names/stats and background data.

## AI bridge
Verified, authenticated, restricted local bridge supports reading state and validated atomic batches for placement and authorized changes. DM adjudicates attacks, damage, healing, conditions, and player decisions. No blanket filesystem/shell access. Manual use works if bridge is offline.

## Non-goals for first release
No full VTT, user accounts, online multiplayer or automatic interpretation of all Pathfinder rules. Milestones split features into independently tested units.
