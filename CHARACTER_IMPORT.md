# Stage 7a — reviewed Mystaria character snapshots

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
already present in the encounter rejects the import rather than overwriting
the token's positions, HP, statuses or initiative. An existing PC is never
silently reclassified. Reconcile updates manually in the combatant inspector.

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

Direct integration with a future approved current-version character sheet,
reviewed reconciliation of field-level differences, structured equipment and
ability records, and portrait file import remain follow-on. No private
campaign record is included in fixtures.

Verification: 166 Python and 46 JavaScript tests pass; browser editor module syntax passes.
