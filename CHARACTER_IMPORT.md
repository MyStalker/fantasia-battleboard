# Stages 7a / 7b-a — reviewed Mystaria character snapshots and reconciliation

## Source investigation

The approved mechanics are still Codex C8 at
`bd5f666a7c9f2ded604dd5310fb0b9a823e50d46`.
The Codex has narrative/campaign character records under `characters/`,
`campaign/characters/` and `campaigns/slate/`. The existing
`campaigns/slate/Lillia_Mystaria_Save_2026-11-10.json` is an earlier character
export containing SPD, injury fields and earlier mana/skill structures. It
is **not** a current HP/d20 combat snapshot and must not be mechanically
converted by the importer. The Combat Lab schemas are calculation/testing
inputs, not authoritative persistent character sheets. The separate
Mystaria game repository is a Godot prototype and Living Codex is the public
rules reader; neither is a current approved tabletop character export.
The separate Mystaria Portia campaign repository was empty when checked.
The repositories have not been changed by this investigation.

The first adapter accepts a consciously reviewed current-version snapshot
rather than guessing conversions or depending on a new sheet service.
Battleboard never reads, writes, updates or synchronizes the referenced
persistent source. Stable character identity is retained separately from the
independent encounter token ID; the source revision is recorded for review.

## Manual workflow

Use Tokens → Import reviewed Mystaria character. Paste a reviewed snapshot
like the example below, set the starting position/elevation and explicitly
classify the token as a PC or NPC. Preview the resulting token and confirm
the exact revision. Imported tokens begin private. Edit portrait, placement,
visibility, equipment notes, and actual current resources with existing
controls. The sheet remains unchanged. A matching source+character ID
already present in the encounter rejects a second import rather than overwriting
the token's positions, HP, statuses or initiative. An existing PC is never
silently reclassified. Use the reviewed reconciliation workflow below for
persistent profile updates; use the combatant inspector for actual live
resource and status changes.

```json
{
  "format":"mystaria-battleboard-character-v1",
  "ruleset":{"id":"mystaria","version":"hpd20-2026-12-12-c8"},
  "character_ref":{"character_id":"synthetic-scout","source":"reviewed-sheet-reference","revision":"source-revision"},
  "name":"Synthetic Scout",
  "stats":{"str":12,"dex":null,"movement_proficiency":null,"abilities":"Reviewed ability notes"},
  "health":{"max":100,"current":70},
  "qualifying_hero":true,
  "shimmer":{"max":100,"current":50,"state":"active"},
  "personal_mana":{"max":20},
  "reserves":[{"id":"implement1","kind":"implement","label":"Reviewed implement","max":4,"current":3}]
}
```

All numeric example values are synthetic, not assumed character values.
`stats`, `health`, `qualifying_hero`, `shimmer`, `personal_mana`, and
`reserves` are optional. Each maximum/current may be omitted/unknown; current
is not defaulted to maximum. `stats` uses only the current approved effective
field names supported by the inspector, not formulas or raw historic
training data. Unknown field names or old ruleset versions reject. The
Shimmer/Health/MP pools use the existing native validation and remain
distinct. Equipment defenses and abilities may be described using current
inspector text fields; no inferred derived stats or ability execution.

## Integration

Authenticated `edit_encounter` operation:

```json
{"type":"import_mystaria_character","token_id":"fresh-token-id","snapshot":{ "...":"reviewed snapshot above" },"placement":{"x":3.5,"y":3.5,"z_ft":0,"player_character":false}}
```

Placement may optionally supply footprint, height_ft, support and an already
registered portrait_asset_id. Artwork import remains available through the
existing portrait UI. Exact preview/digest + DM approval required; one new
token/revision and undo. The source reference is private full-save/preset
data, not added to the existing exported tactical recovery metadata.
The optional Mystaria-only field needs no migration for older saves; older
binaries unaware of the field cannot open a new full save containing it.
No Pathfinder or persistent character record changes.

## Stage 7b-a: review individual changed fields on an existing token

A selected imported token now exposes a collapsible **Reconcile reviewed
character fields** panel (Tokens). Paste a new reviewed snapshot in the same
format and exact rules version; the current Codex and Lab main refs are
unchanged from the original source investigation. The snapshot must carry
the same stable source + character ID. Click Compare, inspect before/after
values, individually check the fields approved by the DM, then Preview and
Confirm selected fields only. Nothing is selected automatically. A changed
encounter, selected token, form edit or revision invalidates the approval.
The engine validates the entire snapshot and final candidate atomically.

Allowed selections:

| Field selector | Meaning |
|---|---|
| `name` | Explicit character name. |
| `stats.FIELD` | One supported effective stat or reviewed equipment/ability note. |
| `max.health`, `max.shimmer`, `max.personal_mana` | Maximum only, never the incoming current value. |
| `reserve.ID.max`, `reserve.ID.label` | Existing matching equipment/other reserve ID and kind only; no creation/removal/type change. |

An explicitly supplied null may be selected for a nullable unknown; an
omitted value cannot be selected. Unchanged selections alone do not write.
Resource maxima must satisfy the current token's actual current values and
the existing Hero Health/Shimmer constraints. For example, lowering below
actual current Health or changing only one of two known linked Hero
capacities rejects the entire batch; no auto-clamping, inferred values or
refill. For a paired capacity change, select both explicit maxima together.

Current Health/Shimmer/Mana and reserve depletion, Guard state, recovery
and knockout markers, conditions, Pressure, ongoing status buildup,
positions, footprint, portrait, visibility, notes, initiative, PC identity,
spent movement/actions, ongoing commitments, and other encounter state
are preserved. Changed effective statistics do not implicitly recalculate
past receipts or a current turn's already-tracked action/movement budget.
Use separate reviewed manual commands for actual combat corrections or
new/removed/changed-kind reserves. No source sheet is read or modified.

The authenticated `edit_encounter` operation uses the same exact revision,
request ID, preview digest and approval mechanism:

```json
{"type":"reconcile_mystaria_character","token_id":"existing-token-id",
 "snapshot":{"format":"mystaria-battleboard-character-v1","ruleset":{"id":"mystaria","version":"hpd20-2026-12-12-c8"},
 "character_ref":{"character_id":"synthetic-scout","source":"reviewed-sheet-reference","revision":"new-reviewed-revision"},
 "name":"Synthetic Scout","stats":{"str":14}},
 "selected_fields":["stats.str"]}
```

The initial import source identity and original source revision remain
unchanged. The private reference records a separate latest partial review
with the reviewed source revision, exactly selected field selectors and a
SHA-256 of the supplied snapshot. This is a review receipt, **not** evidence
that all fields match the sheet or that a remote sheet has been fetched.
Full native save/reload and undo preserve it. The existing private
mechanical journal has the ordered operation and resulting token changes;
the player projection and recovery PNG still omit the entire source
reference. Older executables that do not know this optional nested review
metadata may not read a new full save containing it.

Direct integration with a future approved current-version character sheet,
structured equipment and ability records, enhanced portrait/file import,
and broader UI/Windows release verification remain follow-on. Historical
Lillia export and experimental Lab inputs are not converted. No private
campaign record is included in tests.

Verification: 265 Python and 65 JavaScript tests pass, including private
exact-digest reconciliation, undo/reload, stale/retry handling, max/current
and linked Guard validation, PC/state preservation, reserve ID/kind
matching, legacy/PF rejection, comparison UI logic and static serving.
Editor modules pass syntax checks and HTML IDs are unique. No Windows
visual or deployed portal test is implied.
