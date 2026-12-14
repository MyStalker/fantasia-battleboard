# Stage 5g — layered movement and water previews

## Source boundary

Current Codex main pinned `bd5f666a7c9f2ded604dd5310fb0b9a823e50d46`:
- `22_Combat_Endurance_and_Shimmer_Guard.md`, November 22 approved 30-ft
  movement/Movement proficiency, Dash and Double Dash (see MOVEMENT_SYSTEM).
- Same owner, November 26 current falling/HP recovery: sufficiently deep water
  modifies fall impact, not general swimming, and drowning remains unresolved.
  This stage does not change falling damage or infer whether water is sufficiently
  deep for a particular fall.
- DM_Quickstart_Index and latest changelog: exact aquatic speed, underwater
  weapon/spell restrictions, breath/drowning damage and general terrain
  consequences are not established as universal current formulas. No Pathfinder
  swimming checks, SPD legacy mechanics, old status math or experimental
  Combat Lab formulas are imported. DM supplies ability-specific rulings.
- Ash has its own approved terrain concept in `35_Magical_Media_and_Contests.md`
  (section on extinguished fire/ash); automatic fire-to-ash, timing, current
  Burning delivery and other spell-specific terrain interactions remain a
  separate stage. Configured terrain multipliers/hazard annotations already
  support manual use. No canon files changed.

## Geometry and editor

The private **Movement → Inspect path geometry** button works without an active
movement budget or DM ruling. Paid/displacement preview also runs this inspection
before the existing revision-checked transaction preview. Paths are ordered
absolute token base XYZ waypoints; same axis-aligned rectangular footprint
throughout. Exact swept rectangle against rectangle or circle (disk plus
footprint Minkowski sum), intersected with known vertical body/terrain intervals.
Boundary-only tangency is distinct from interior overlap. Unknown heights or
extent are explicitly unresolved. Terrain regions and temporary zones are
separate contacts; even noncombatant/object tokens are body candidates. Contacts
include segment indices and parametric entry/exit; body occupancy is evidence
rather than guaranteed impassability. No hostile control, threat, ability,
support or reaction decision inferred. Teleport checks only its destination,
rather than physically traversing intermediate space.

Water uses mapped surface and optional bed, and reports vertical relationship at
start/end, including above surface, partial immersion, submerged extent,
unknown body/bed, below/intersecting bed; horizontal footprint containment is
independent. Report is geometry, not proof of breath access, swimming or support.
A submerged support selection without established mapped fluid is flagged, not
silently changed. Overlapping platform, swimmer and flyer retain distinct
vertical contacts. Attack path preview reports per-water-region fluid distance
when depth is known (including boundary contact; not sum across overlapping
regions), otherwise unknown; configured sight/effect obstructions are separated
into intersecting and unresolved extent. Cover remains authored notes; no attack
penalty, status, damage, breath clock or automatic line-of-effect ruling.

## Explicit opt-in walking cost

The default policy remains manual. New encounter table ruling `layered_euclidean`
allows blank cost on a simple planar walk with known ground/terrain support.
Cost is integrated *at the center/base* along the path, using explicit positive
surface multipliers (and no category defaults); footprint is used for geometry/
obstruction, not distance-to-cost. Each contacting surface must explicitly
permit traversal and provide a multiplier, must be at the base elevation,
and must not be a water or overlapping physical volume. Same-factor overlaps
count once, conflicting overlapping factors or travel along a cost boundary need
manual adjudication. Configured restrictions, any actual/possible body contact,
unknown geometry, hazards, temporary zones, other movement modes, retreat or
statuses require manual cost. No implicit universal Euclidean or material
movement rule. The original simple-clear Euclidean policy now also fails
closed on actual/possible body occupancy and zones, unusual support or status;
old saved budgets/receipts remain unchanged.

Manual cost and required explicit DM path ruling remain the override, including
for configured restrictions; ordinary spending still checks action restrictions
and remaining budget. Avoid using positional corrections to evade mechanics.
Unknown breath, abilities, attacks, maneuvers, ZOC/control and reactions are not
decided by the geometry result. Existing policy frozen per committed turn.
No new required save field; older saves load; new optional policy/cost-source
enum values require updated software. Existing full movement receipt retains
path, cost source, adjudication and revision; inspection report is read-only.

## Authenticated integration

Existing private `preview_mystaria_targeting` exact-revision call:
```json
{"expected_revision":17,"movement":{"token_id":"synthetic-hero","path":[{"x":5.5,"y":2.5,"z_ft":-8}],"mode":"swim","support":"submerged"}}
```
Response includes `movement.terrain_contacts`, `water_positions`,
`body_contacts`, `configured_restrictions`, `review_required`,
`configured_walk_cost_ft` (nullable), `legal_movement:null`. Read only.
`path` and `area` remain supported in the same call. To spend movement use
existing reviewed `edit_encounter` with exact revision, preview_digest and DM
approval. New policy via `set_movement_policy` has no other schema changes.
No player-safe projection change (PR #50 still deferred), no real data mutation.
Windows visual/offline and hosted MCP deployment smoke remain pending.

Verification: 210 Python and 55 Node tests pass (including synthetic authenticated
bridge/editor checks and existing PF regressions); JS module syntax and unique
HTML IDs checked.

Stage 5h exception: managed Hot and Cold Ash are known actual surfaces costing
2×. The layered walking cost may calculate Hot Ash traversal while explicitly
reporting separate Burning exposure review; generic hazards still require DM
cost. See [FIRE_AND_ASH.md](FIRE_AND_ASH.md).
