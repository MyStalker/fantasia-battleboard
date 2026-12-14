# Mystaria movement ledger — Stage 2b

Implemented against Mystaria Codex
[bd5f666](https://github.com/MyStalker/mystaria-codex/blob/bd5f666a7c9f2ded604dd5310fb0b9a823e50d46/22_Combat_Endurance_and_Shimmer_Guard.md):
Nov 22 “Skill-based progression prices, Dexterity proficiencies, movement ladder”
and “movement and initiative as distinct Proficiencies; 30-foot base and Double
Dash escape.” Apply the current additive HP/d20 conversion, not superseded
SPD, legacy 1.5×/2× Dash, or old Technique contests.

## Approved facts vs DM configuration

- Ordinary working baseline 30 ft with effective Movement proficiency: +5 ft
  per complete 2, capped at 80 ft ordinary permanent movement (only the
  nonnegative case). Use actual effective proficiency as DM-supplied input;
  not purchased ranks or an invented attribute bonus. If an exceptional
  allowance, temporary modifier or restriction applies, enter the final
  ordinary allowance and reason explicitly instead. Null proficiency is
  unknown, not zero. Zero allowance is accepted for a DM-adjudicated restriction.
- Ordinary allowance ×1, Dash ×2 (one action), Double Dash ×4 (two actions).
  Dash commitment includes its selected allowance; no extra independent attack.
  The [Stage 4A action ledger](ACTION_ECONOMY.md) shares the two-action budget.
  Tracked turns mirror nonmovement spending; pre-upgrade turns retain the
  DM-entered counter until adopted.
- Exact diagonal/vertical movement costs and ordinary movement's action cost
  remain unapproved. Default encounter policy: DM-entered movement cost,
  ordinary action cost unknown. The DM may explicitly select 0 or 1 action for
  ordinary movement and optionally choose Euclidean distance for simple clear
  paths as a **local table ruling**, recording a note. No automatic change to
  Codex or assumption these are universal rules. Dash/Double Dash can be
  committed using their approved costs even while ordinary timing is unresolved.
- Double Dash first departing retreat tile exempts hostile control only.
  The ledger flags that exemption for the first declared retreat route of a
  Double Dash commitment, not repeated for later segments/spending. The DM
  adjudicates whether the first tile actually qualifies; no immunity to walls,
  restraints, later control or reactions. No invented Technique/zone contest,
  no automatic opportunity attack.

## Editor flow

1. Open **Movement** in a tagged Mystaria encounter. Select the active actor or
   a different token for explicit displacement. Record encounter rulings if
   necessary. Changes affect future uncommitted turns; existing commitments
   freeze the exact policy.
2. Provide effective proficiency (0 if truly untrained) OR a DM-set ordinary
   allowance, with required reason for the latter. Select ordinary/Dash/Double
   Dash and enter other actions already spent. Press **Commit allowance**.
   It cannot be committed repeatedly in the same numbered round/actor; undo
   before changing a mistaken commitment. Record other actions as needed
   (explicit DM correction is supported).
3. Enter 1–32 ordered absolute X/Y squares and Z feet, or turn on capture
   selected-token drags as waypoints. These are planned positions, not moves;
   the token stays at its original committed position. Unchecking capture
   returns to positional corrections. Multiple captured destinations form an
   ordered path. Choose mode, optional end support, retreat flag and cost.
4. Record the DM path adjudication. A conservative horizontal terrain/footprint
   bounding-box preview lists possible contacts, not collision or traversability.
   Manual cost is required for any potential region intersection, retreat,
   condition, non-walking mode or vertical change and for the default manual
   policy. Only with the explicitly selected Euclidean policy may a simple
   planar walk without those candidate constraints omit cost. All cases require
   DM review of actual geometry, support, hidden obstacles, control and status
   restrictions. A measured distance is not proof of legality.
5. **Preview movement** shows geometry, spent and remaining feet/actions,
   possible terrain IDs and retreat exemption. **Commit previewed movement**
   submits the same revision-checked command. Stale state or changed form
   invalidates approval; no RNG. The board displays the planned path and latest
   committed movement event. Normal drags and token coordinate edits remain
   position corrections without changing movement budget.
6. Forced displacement or teleportation uses a separate mode, explicit path and
   DM ruling; it does not automatically charge ordinary movement. Actual source
   ability, action/resource cost, fall damage and collision remain separately
   adjudicated. Out-of-turn forced movement of character tokens is supported.

## State, persistence and MCP

Optional `mystaria_movement` on tagged Mystaria v2 only: encounter policy,
turns keyed by (round, token ID) with immutable commitment/base/policy,
movement and other action expenditure, feet spent and movement count; recent
movement events (128) include path, adjudication, geometry, cost and candidates.
No automatic changes to existing saves. All commands use the same shared
validation, optimistic revision and undoable transaction. Going back to an
already visited round/token restores its existing allowance rather than granting
a reset. New combat after deliberate termination starts a fresh turn ledger.
Cap 1,000 turn records per combat fails closed rather than silently losing a
budget. Recent movement-event sequence is within the undoable snapshot; it is
**not** the final immutable mechanical handoff cursor (Stage 4/6).

JSON save, recap and portable bundle keep metadata. In accordance with the
existing tactical recovery's limited scope, legacy recovery PNG retains the
numerical movement budgets/policy but not the new route trail or free-text
ruling notes; recovered note placeholders are explicit. Player export filtering
otherwise unchanged per author deferral. Old recoverable exports remain private.

Commands within authenticated `edit_encounter`:
- `set_movement_policy`: `policy:{distance_method:"manual"|"euclidean",
  ordinary_action_cost:null|0|1,ruling}`.
- `begin_movement_turn`: `token_id,commitment:"ordinary"|"dash"|"double_dash",
  base:{effective_proficiency,override_ft,ruling},other_actions`. Exactly one
  of proficiency or override is nonnull.
- `set_movement_other_actions`: `token_id,other_actions`.
- `spend_movement`: `token_id,path:[{x,y,z_ft}],mode,
  cost_ft,retreat,ruling,support?`. Path excludes current position. Cost
  null only when eligible under the explicit Euclidean table policy.
- `displace_token`: `token_id,path:[{x,y,z_ft}],mode:"forced"|"teleport",
  ruling,support?`.

Each movement batch requires final preview_digest and explicit DM confirmation
for bridge application, with the paired expected revision and same request UUID
on retry. Local editor previews without persistence then explicitly commits.
Read-board summary contains current budget and latest event; full DM-state read
contains all stored movement entries. Existing PF tools and record formats
unchanged. Legacy PF turn resolver still rejects Mystaria. No unauthorized PC
choice; only record DM/player-approved facts. Do not use corrections to silently
avoid costs.

## Remaining scope

Tile brush/erase and rectangular fill are now implemented in [TERRAIN_PAINT.md](TERRAIN_PAINT.md). Actual layered swept collision, automated traversal, all native zone control/interrupt contests, ordinary movement/action and metric canon ruling, and real Windows/browser release checks remain. See [combatant resources](COMBATANT_RESOURCES.md), [action economy](ACTION_ECONOMY.md), [DIRECT_ATTACKS.md](DIRECT_ATTACKS.md) and [NAMED_STATUS_EFFECTS.md](NAMED_STATUS_EFFECTS.md) for subsequent mechanics.
Neither player export privacy PR #50 nor production deployment is included.

Verification: Linux 102 Python and 36 Node tests pass, original PF regression
suite intact. Synthetic fixtures cover baseline/training/cap, Dash commitments,
unknowns, action accounting, manual and configured Euclidean path, possible
terrain contact and manual adjudication, retreat flag, forced/teleport,
preview/stale/undo/redo, same-turn revisits, reset after ending combat,
JSON/bundle/limited PNG backup, bridge digest and idempotence, PF rejection.
Browser syntax and literal DOM IDs checked; real browser/Windows smoke not
verified due missing Chrome binary in the development environment.

Stage 5g adds the opt-in `layered_euclidean` cost policy and read-only swept path inspection; see [LAYERED_TRAVERSAL.md](LAYERED_TRAVERSAL.md) for exact scope. Manual cost remains the default and override.
