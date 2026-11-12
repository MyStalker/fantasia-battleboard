# Fantasia Battleboard — Architecture v0.1

**Status:** User-approved architecture draft, November 11, 2026. Details marked *to validate* require prototypes or implementation reviews. These documents do not claim working software.

## Goals and non-goals

The Battleboard is a single-DM, local-first tactical visualization and encounter tracker with structured ChatGPT assistance and player-safe PNG exports. It is not a full virtual tabletop, remote multiplayer service, or automatic Pathfinder referee. The DM controls rulings, character agency, and encounter outcomes. Manual operation is a first-class requirement when the AI bridge or internet is unavailable.

## Components and boundaries

```text
DM browser (HTML/CSS/JS) --validated commands--> Local Python API
       |                                      | 
       | renderer/preview                     v
       |                                Encounter state engine
       |                                   |     |       |
       |                                   |     |       +-- revisioned operations/undo
       |                                   |     +---------- save/recovery JSON
       |                                   +---------------- asset catalog
       v
Player-view projection (strictly filtered) --> common renderer --> sanitized PNG

Authenticated ChatGPT adapter --> restricted command API --> same state engine
```

**Frontend:** HTML/CSS/JavaScript with a canvas-based arena renderer, plus standard browser controls. Framework choice is intentionally not fixed. **Backend:** lightweight Python HTTP server (FastAPI is the initial candidate), serving UI, assets, and a limited REST-style command API; a local push channel (WebSocket or similar) may be added after proving need. **Storage:** versioned encounter JSON and separately managed image assets, with atomic save and safe recovery strategy. All choices remain subject to a small technical feasibility prototype.

## Authority and data flow

There is exactly one authoritative **DM encounter state**. The browser UI and ChatGPT bridge submit operations to the same validation path. The renderer only displays immutable snapshots. A player projection is created by strict information filtering and cannot read private fields. The PNG exporter receives only this filtered representation, not the original DM state.

Distinguish clearly between:
- **Presentation changes:** token positioning corrections, crop adjustments, labels, annotations.
- **Game-state changes:** damage, healing, resources, conditions, or initiative transitions. Require DM-confirmed outcomes; never generate a dice result without a confirmed roll or explicit GM instruction.

## Coordinate model

- Logical arena origin is the upper-left; X increases east/right, Y increases south/down. Coordinates are stored in **grid-square units**, not screen pixels. They may be fractional for smooth drag/placement if accepted by implementation tests.
- Each arena stores width/height in squares, `feet_per_square` (default 5), background image alignment, and terrain elevation.
- Token anchor represents the **center of its footprint**, with footprint width/height in squares and an unambiguous facing (optional at first).
- Each token stores **absolute Z in feet** relative to the arena's reference zero. Local ground elevation is derived from terrain geometry; height above ground is `absolute_z - local_ground_elevation` when meaningful.
- Terrain and altitude are separate. A creature on a balcony 20 feet above the arena datum and a creature flying 20 feet over the floor may share absolute Z but differ in physical support.
- Rendering converts world coordinates to pixels; background replacement, viewport zoom, and PNG resolution must not change game coordinates.
- Pathfinder 1e distance rules are implemented in an isolated rules module. Pure 3D Euclidean distance is not automatically equivalent to legal Pathfinder movement or reach; see [PF1E rules](docs/PF1E_RULES.md).

## Encounter schema (illustrative, not final JSON Schema)

```json
{
  "schema_version": 1,
  "encounter_id": "example-arena",
  "revision": 0,
  "arena": { "width_squares": 20, "height_squares": 14, "feet_per_square": 5 },
  "assets": {},
  "terrain": [],
  "tokens": [
    {
      "id": "example-ally-1", "name": "Ally", "x": 3.5, "y": 5.5,
      "absolute_z_ft": 0, "footprint": { "w": 1, "h": 1 },
      "portrait_asset_id": null,
      "hp": { "current": null, "max": null }, "ac": null,
      "conditions": [], "initiative": null,
      "visibility": { "token": "player", "name": "player", "portrait": "player", "hp": "dm", "ac": "dm" }
    }
  ],
  "combat": { "round": null, "turn_token_id": null },
  "effects": [], "annotations": [], "operation_log": []
}
```

All absent/unknown visibility fields MUST default to DM-only, including the background, labels, stats, effects, and annotations. Real encounter data remains outside code fixtures unless explicitly approved. The final schema must define units, min/max values, null behavior, stable IDs, coordinate and footprint conventions, migration policy, and validation errors.

## Assets and portraits

Portraits and backgrounds have stable asset IDs. A portable encounter package contains versioned JSON and the referenced image assets; browser object URLs and absolute local paths are never durable references. Crop/zoom/focal point are editable metadata, not edits to the source asset. Use safe filenames and avoid path traversal. Asset files must be validated by actual decoded content type and size, not extension alone.

For player exports, a DM-only background cannot be exported; replace it with an approved player background or explicitly safe public layer set. Merely covering secret map markings with opaque shapes is not a safe method.

## Edits, persistence, history, and conflict control

- All changes are validated operations producing incremented encounter revisions.
- The API accepts an `expected_revision`; stale writes fail unless the DM deliberately reconciles them.
- A batch either fully validates and applies or changes nothing.
- Undo/redo reverses committed operations according to a defined scope; preserve meaningful user intent and never silently replay stale AI suggestions.
- Use atomic write-then-replace save transactions, backups, and periodic recovery snapshots. Restore behavior requires tests simulating interrupted and corrupted saves.
- Keep event logging bounded and separate from exported player images and potentially private encounter data.

## Bridge connectivity and trust

A local API is **not automatically reachable** from ChatGPT. First prove local command reliability, then implement an explicitly supported connector/gateway for remote operation. Do not repurpose the existing Mystaria gateway by assumption. Bind to `127.0.0.1` by default; never expose unrestricted commands, filesystem write access, or unauthenticated endpoints. Restrict operations, validate all inputs, authenticate the connection, rate-limit as appropriate, and provide DM approval for consequential game-state updates. See [bridge protocol](docs/BRIDGE_PROTOCOL.md).

## Rendering and privacy

Use a single rendering core for editor previews and PNG outputs. Player export must operate exclusively on a **sanitized projection** (a new allowlisted object), not mutable DM data with flags hidden in CSS or drawing overlays. Deny unknown fields and unapproved identities by default. Ensure exported images have no DM metadata, hidden layers, or secret annotations. Provide an exact player-preview stage and test for accidental disclosure at component and integration levels.

## Extensibility

Rules measurement, bridge protocol, storage, assets, and render views should be modular. Resist adding a database, public server, dedicated player client, or complex framework until justified by tests or observed needs. Do not hardcode Fantasia lore into generic engine code.

## Milestone 0 acceptance

Architecture, core ADRs, roadmap, feature scope, bridge protocol, PF1E rules notes, and a handoff are documented; no implementation claims are made. Main remains stable until a reviewed change is merged. See [acceptance criteria](docs/ACCEPTANCE_CRITERIA.md).