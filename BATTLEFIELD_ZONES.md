# Stage 5c — Mystaria temporary battlefield volumes

Temporary magical and physical effects are a separate `mystaria_zones`
layer. They do not become permanent terrain, a floor that supports creatures,
or a wall just because a visual overlay exists. Full encounter saves,
portable encounter state, undo/redo, and local mechanical handoff retain
zone records. As in the older Mystaria source-field work, the new private
zone field is intentionally not embedded in legacy recovery PNG metadata;
use the full DM encounter save/portable state to recover zones. Existing
deferred player PNG metadata audit remains separate.

## DM controls

Select Zones, add a field, then set its label, rectangular/circular
footprint, position, base and optional vertical extent, and color. Move or
reshape it by editing coordinates. It is initially DM-only. Reveal geometry
with the share checkbox (no private name, source or mechanical notes in
the player projection). Dashed translucent overlays appear in overhead and
side views without changing the terrain support calculation. Unknown extent
is displayed as a plane in the side view and remains unknown for exact
targeting. Use Preview current footprint candidates after saving an actual
extent; this opens the existing Targeting volume preview.

The DM may label an effect ordinary/visual, smoke, darkness, wall/barrier or
hazard, and explicitly configure sight obstruction, effect obstruction,
cover and hazard notes. These are editor descriptions/configuration, not
automatically approved Mystaria spell damage, cover modifiers or terrain
movement rules. The bridge and full state also accept existing validated
terrain property fields for the zone; the category alone does not block,
slow, damage or support a creature. Actual smoke-filled tile consequences
use the reviewed smoke calculation, not visual inference.

Optional `expires_at_elapsed_round` is an explicit DM-entered deadline on
the existing elapsed-round clock (not an inferred duration). A zone is removed
when the clock advances to that value; blank requires DM removal. The
elapsed clock progresses by normal initiative boundaries, and expiry is part
of the same committed revision, preview, recap and undo. Nonstandard timing,
per-creature triggers, attached motion, concentration, shape-specific and
hazard mechanics remain manual until approved.

## Remote edits

Existing authenticated `edit_encounter` preview/digest/approval.

```json
{"type":"put_mystaria_zone","zone":{"id":"synthetic-field","name":"DM-confirmed effect","x":3,"y":2,"width":2,"height":2,"shape":"circle","elevation_ft":0,"height_ft":10,"color":"#ac83ec","source_token_id":"caster","expires_at_elapsed_round":5,"visibility":{"terrain":"dm"},"terrain_properties":{"category":"ordinary","blocks_effect":false,"blocks_sight":false}}}
```

`remove_mystaria_zone {zone_id}` removes an exact zone. Updating the same ID
moves/reshapes it without creating a second effect. Preview changes include
`mystaria_zones` and target path contact candidates use `zone_id` rather than
`terrain_id`. The same explicit volume and unknown-height boundaries apply.
Do not use Pathfinder's `put_effect` in Mystaria. New optional Mystaria field
does not require migration of old saves; older binaries unaware of zones
cannot load new full saves containing them.

Acceptance: synthetic distinct layer and movement, explicit expiry and
undo, configured terrain/zone contact without legal targeting inference,
private/player visible geometry, save/reload, remote preview/digest and PF
rejection. Side view bounds include the vertical zone without using it as
a supporting floor. Windows visual smoke still pending.

Verification: 176 Python and 47 JavaScript tests pass, plus module syntax checks.
