# Encounter State Engine

Run the suite from the repository root with Python 3.10 or newer.

```powershell
py -3.10 -m unittest discover -s tests -v
```

The engine uses the Python standard library. The synthetic [encounter fixture](../tests/encounter.json) exercises ground, elevated terrain, and flight. It includes asset references for validation without requiring image files.

## Python entry points

- `new_encounter(width_squares, height_squares, feet_per_square=5)` returns a validated blank state with a new UUID.
- `EncounterEngine(state)` starts an in-memory session. `EncounterEngine.create(path, state)` creates a new durable session in an existing directory. `EncounterEngine.open(path)` reloads it.
- `snapshot()` and `history()` return independent DM copies.
- `submit(command)` accepts the [bridge envelope](BRIDGE_PROTOCOL.md#envelope) with a request ID, encounter UUID, expected revision, 1–100 ordered operations, and optional `preview_only`. A preview returns the proposed next state and leaves state, disk, and history untouched.
- `undo(expected_revision=..., steps=1)` and `redo(expected_revision=..., steps=1)` restore the requested number of available batches in one new revision. A new batch clears redo.

```python
from pathlib import Path

from battleboard.engine import EncounterEngine
from battleboard.schema import new_encounter

state = new_encounter(20, 14)
engine = EncounterEngine.create(Path("local-data") / "arena.json", state)
engine.submit({
    "request_id": "place-ally",
    "encounter_id": state["encounter_id"],
    "expected_revision": 0,
    "operations": [{
        "type": "add_token",
        "token": {
            "id": "ally", "name": "Ally", "x": 3.5, "y": 5.5,
            "absolute_z_ft": 0, "footprint": {"w": 1, "h": 1},
        },
    }],
})
```

Create the ignored `local-data` directory before running the example.

## Version 2 ruleset identity

New explicitly selected encounters use `schema_version: 2` and required
`ruleset: {id, version}` as described in [ruleset architecture](../RULESET_ARCHITECTURE.md).
`new_encounter(..., ruleset="pf1e")` or `ruleset="mystaria"` creates v2;
omitting the keyword preserves legacy v1 programmatic compatibility. Version 1
saves are implicitly PF1e and are not rewritten to version 2. All current/history
snapshots must have the same version and ruleset. Unsupported ruleset versions
fail closed. No operation can switch an existing encounter.

Mystaria manual mode accepts shared positions (corrections, not charged
movement), ordinary Health, notes, manual condition labels, entered initiative
and shared artwork/terrain. Mystaria geometry-only range and DM-defined terrain properties/water are available (see [terrain design](../TERRAIN_SYSTEM.md)). PF1e movement costs, AC/reach, attack resolution,
timed status/effect templates and automatic PF turns reject. The dedicated
ruleset adapter will expand in later stages. Legacy PF state specification below
continues to apply without changed calculations.

Mystaria optional token resource records and supplied statistics are documented in
[combatant resources](../COMBATANT_RESOURCES.md). Dedicated confirmed operations
validate and log pool changes; old saves need no migration or invented defaults.

The Mystaria [direct attack resolver](../DIRECT_ATTACKS.md) atomically resolves
a committed physical, energy or hybrid attack and updates approved Health/Shimmer
pools. Missing energy adjudication or ambiguous routing yields a blocked preview.

[Pressure and control checks](../PRESSURE_AND_MANEUVERS.md) reuse the active
committed offense and persist a DM maneuver receipt. An approved condition
label commits atomically with success.

The [Mystaria status tracks](../STATUS_BUILDUP.md) preserve each combatant’s
buildup, effective thresholds, independent clocks and approved outcome. Status
updates use their own DM-approved operations and persist undoable receipts.

The optional Mystaria [action ledger](../ACTION_ECONOMY.md) persists
round/actor commitments and holds, and validates the shared movement budget.
A tracked turn cannot be removed or advanced while a decision/action is pending.

Mystaria also supports a separate optional movement ledger (see [movement system](../MOVEMENT_SYSTEM.md)) with local policy, round/token commitments, spent feet and path records. The original move_token remains a correction; paid movement is a distinct revision-validated operation.

## Version 1 state

| Field | Contract |
|---|---|
| `schema_version`, `encounter_id`, `revision` | Version 1, canonical UUID, and a nonnegative JavaScript-safe integer. |
| `arena` | Width and height from 1 to 10,000 whole squares. Scale from 0.001 to 10,000 feet per square. Optional background asset ID or null. |
| `tokens` | At most 1,000 tokens with unique IDs. X/Y are the footprint center in squares from the upper-left. The entire positive footprint fits within the arena. Absolute Z is a signed distance in feet from the arena datum, bounded to ±100,000 feet. Fractional positions, footprints, and altitude are supported. |
| `terrain` | At most 1,000 regions with unique IDs, top-left bounds in squares, and absolute elevation in feet. Shape defaults to rectangle. A circle uses equal width and height for its diameter. Both shapes must fit within the arena. Optional color uses six-digit hex. |
| `assets` | At most 1,000 records keyed by ID. Each record has a kind (`portrait` or `background`) and a portable filename. Asset references must resolve to the correct kind. |
| `combat` | Round and active token ID. Both fields can be null. An active token must exist and requires a positive round number. |

Token `support` may be `ground`, `terrain`, `air`, or null. It is an explicit description of physical support. The engine stores altitude and terrain geometry for later tactical calculations. Optional token properties include portrait reference and crop, HP, AC, initiative, conditions, and visibility. Portrait crop is null or an object with normalized center coordinates `x` and `y` from 0 to 1 and `zoom` from 1 to 4. HP and AC can be unknown. Current HP can be negative. Missing visibility classifications are DM-only by policy. The engine returns DM state for trusted consumers and leaves public projection to Milestone 3.

Non-encounter IDs are case-sensitive, 1–128 ASCII characters, and use letters, digits, periods, underscores, and hyphens. IDs begin with a letter or digit. Callers assign fresh token IDs on addition. Unknown fields and unsupported schema or save versions produce explicit errors. Version 1 is the first persisted format.

## Commands

| Operation | Payload fields beyond `type` |
|---|---|
| `add_token` | `token` record with its own stable ID. |
| `move_token` | `token_id` and `position` with `x`, `y`, `z_ft`, and optional `support` and `footprint`. |
| `remove_token` | `token_id`. |
| `set_token_properties` | `token_id` and `properties` with name, footprint, or optional token fields. HP, AC, initiative, and condition changes also require `dm_confirmed: true` on the operation. |
| `set_arena` | `changes` with updated arena fields. Background and scale changes preserve token coordinates. |
| `put_asset`, `remove_asset` | `asset_id` and, for put, a complete `asset` record. |
| `put_terrain`, `remove_terrain` | A complete `terrain` record for put or a `terrain_id` for removal. |
| `set_combat` | Complete `combat` record and `dm_confirmed: true`. |

Operations use the arena dimensions in effect at their position in the batch. The full resulting state, including its asset and active-token references, must validate before the batch commits. A successful batch advances the revision once. The confirmation field records a trusted caller's confirmation. The authenticated bridge validates its allowlisted edits before submitting them to the engine.

## Save and recovery

Each durable commit writes the current encounter, undo/redo stacks, and audit history in one versioned JSON document. The engine retains up to 30 batches for undo and 100 history entries. It checks the existing document under an OS file lock, saves the previous valid document to a sibling `.bak`, then flushes and atomically replaces the primary from a temporary file in the same directory. The writer uses compact UTF-8 JSON; older indented saves remain compatible and the previous raw bytes are retained in the backup. Concurrent or stale durable sessions fail with a save conflict. A failed save leaves the in-memory revision and undo stacks at the last committed state.

If the primary is missing or corrupt, `EncounterEngine.recover(path)` explicitly restores the backup, when available. Recovery advances the backup revision by two to skip a potentially lost primary revision and records a recovery event. A readable save with an unsupported version is preserved. Restarting after process interruption and handling corrupt JSON are covered by tests. Power-loss behavior is unverified.

To recover from PowerShell, stop the editor for that save, then run the following with your encounter path.
The command restores the backup and exits. Start Battleboard again afterward.

```powershell
py -3.10 -m battleboard.editor --file "local-data/remote-mcp-demo.json" --recover-backup
```

The [manual editor](MANUAL_EDITOR.md) uses this engine over a localhost HTTP connection and stores normalized PNG artwork beside the save. Remote bridge authentication and request deduplication, Pathfinder calculations, and player PNG projection are later milestones.
