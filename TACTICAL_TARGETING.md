# Mystaria tactical targeting — Stage 5a

The DM-only Targeting tab and authenticated `preview_mystaria_targeting` read
the current state at an exact revision. Nothing is saved, no action or resource
is spent, and no roll is generated. Pathfinder tools and rules are unchanged.

* Select a source and target, and supply the actual attack-path endpoint heights
  above their bases. Results contain center and body-gap geometry, 3D sightline
  length, and explicit terrain contacts at the measured altitude. A region
  with missing vertical extent is a candidate, not a definite obstruction.
  Water uses surface and known depth; generic visual spell effects are not
  inferred to be walls. Configured sight/effect obstruction and cover text
  are reported separately, not silently converted into combat modifiers.
* A circle, rectangle, or boundary polygon (including a DM-defined line or
  cone) defines a horizontal footprint and a lower/upper elevation in feet.
  Contacts with creature or object footprints, including boundary contact,
  are candidates. Unknown creature height may require review. The DM defines
  actual line width, cone angle and legal attack eligibility, and may exclude
  or include candidates after reviewing the rule. Overhead overlays show the
  area/path; candidate tokens are highlighted in both views.
* Smoke calculation: approved source
  [public/players/combat.md, Smoke](https://github.com/MyStalker/mystaria-codex/blob/bd5f666a7c9f2ded604dd5310fb0b9a823e50d46/public/players/combat.md)
  and [public/players/disciplines.md, Attack commitment and Smoke Sense](https://github.com/MyStalker/mystaria-codex/blob/bd5f666a7c9f2ded604dd5310fb0b9a823e50d46/public/players/disciplines.md),
  C8. On a five-foot grid, the DM confirms distinct actual smoke-filled
  tiles on the selected sightline, including occupied endpoint smoke tiles.
  Each counted tile is −2 Attack; at −10 or worse smoke alone prevents sight
  and direct attacks. When actual Smoke Sense applies, occupied endpoint
  tiles are omitted. Board coordinates and footprint contact are validated.
  Smoke extent, boundary ambiguity, special movement/defense and ability
  eligibility remain DM decisions. No smoke value is assumed absent confirmation.

## MCP argument examples

```json
{"expected_revision":12,"path":{"source_token_id":"wolf","target_token_id":"guard","source_z_ft":2,"target_z_ft":4,"smoke":{"tiles":[[1,2],[2,2],[3,2]],"endpoint_tiles":[[1,2],[3,2]],"smoke_sense":false,"dm_confirmed":true}}}
```

```json
{"expected_revision":12,"area":{"shape":"circle","center":[4.5,5.5],"radius_ft":15,"bottom_ft":0,"top_ft":10}}
```

Rectangle uses `from:[left,top]`, `to:[right,bottom]` instead of center/radius.
Line, cone and polygon use an explicit boundary `vertices:[[x,y],...]`.
Both path and area may be previewed in one call. The authenticated bridge is
bound to one encounter; stale revisions and PF states reject. Coordinates are
grid units; heights, radius and distances are feet. Results are private.

## Gate and remaining scope

Synthetic tests cover known/unknown altitude, overlapping vertically stacked
tokens, area shapes, obstruction contact, smoke endpoint behavior, stale
revision, wrong encounter, authentication, PF rejection and non-mutation.
155 Python and 45 Node tests pass; editor and board module syntax checks pass.
No new persisted fields or migrations, no changes to player export filtering.

Prepared defense trigger execution, persistent Mystaria spell-zone lifecycles,
automated terrain smoke occupancy, legal reach, exact special terrain rules,
and table-approved targeting policies remain separate work. Windows visual and
hosted MCP deployment tests are not claimed by this change.
