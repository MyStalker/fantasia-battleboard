# Stage 5i — reviewed Erosion, Lightning, Sonic / Deafened

## Approved source mapping

Current MyStalker/mystaria-codex main pinned
`bd5f666a7c9f2ded604dd5310fb0b9a823e50d46`. Current additive HP/d20 only:
- `35_Magical_Media_and_Contests.md`, November 24 “Erosion, Air
  amplification, Lightning discharge and restricted elemental test scope”:
  Erosion at 1× effective status HP reduces ER by 25%, 2× by 50%; optional
  full accumulated Erosion transfer on actual qualifying Freeze/Lightning
  contact, receives Erosion reduction for status damage. Resistance
  sequencing, rounding, critical transfer and material interactions open.
  Lightning triggers at 1× loss of one action, 2× initial Stun then subsequent
  paralysis; resets accumulated buildup immediately on trigger, active
  condition persists for three affected turns. Exact action-loss timing,
  repeated application and distinction between Stun/paralysis explicitly open.
- Same owner November 24 “Freeze potency and expanded Wakecraft test scope”
  confirms advanced-incapacitating half outgoing status-applying Power and
  unmodified default pure-status multiplier, no old Freeze multiplier.
- Same owner November 26 “Sonic status” and “Sonic acoustic interference”:
  at 0.5× current effective status HP scramble dependent Acoustic Sensors until
  buildup below that; standard 1× two PP (before counters), advanced 2×
  one-turn Stun and persistent Deafened with two PP until magical healing;
  while Deafened reject more Sonic condition, **not physical Sonic damage**.
  Use ordinary advance-incapacitation half outgoing status Power. Hearing/
  construct/module eligibility, healing/reset/expiry timing and precise
  equipment routing remain open.
- Same owner “Unified status engine” November 22 and current
  `public/players/conditions.md`; existing generic default effective ordinary
  HP threshold, Hero HP floor, three-round accumulation review, independent
  active durations, criticals and counters. No SPD, pre-HP wound ratios or
  speculative Combat Lab formulas.

## Implementation

Managed profiles are optional metadata on the existing status tracks, not
replacement pools. The **Statuses → Advanced elemental statuses** panel
previews/reviews all operations. Generic old/manual records are preserved as
manual; reconcile an existing same-name track before creating a managed
profile (never silently discard or migrate it). Managed generic mutation
and duplicate pools are rejected; explicit `manualize` returns exceptional
remaining restrictions to DM custom status management without deleting actual
buildup/tier or refunding actions. Actual attack/ability legality, material
contact, immunity, delivery, armor/ER, costs, player agency and roll are
verified externally as with existing reviewed status application.

- **Erosion:** status summary shows exact 1/0.75/0.5 ER factor and unrounded
  effective reference from recorded base ER. Does not overwrite base stat or
  double-adjust direct attack's already adjudicated effective ER/damage. The
  direct attack inspector suggests the factor/reference; supplied actual ER
  and mitigation remain reviewed because rounding/sequencing are unresolved.
  Transfer consumes all current accumulated Erosion and its active effect
  atomically; destination receives DM-confirmed delivered points *before
  transferred Erosion* plus all transferred points exactly once.
  Existing Freeze named restrictions activate if qualified; Lightning trigger
  resets pool. Receipt contains destination, transferred and delivered amount,
  combined points, ER factor, nullable base and unrounded ER reference. No
  automatic status-damage multiplier, critical transfer duplication or extra
  damage/attack. Due clock or unresolved current target prevents application.
- **Lightning:** separate three-turn affected-condition clock, reset buildup at
  threshold. Reapplication while active requires DM manual adjudication,
  not invented stacking. Affected current actor must record an explicit review
  before committing any action/paid movement or leaving actual turn. Standard
  review chooses actual `loss` (dedicated one-action resolved forfeiture,
  capacity/movement mirror preserved), `loss_manual` (already accounted
  actual prior expenditure or exact resolved one-action nonoffensive ID;
  no duplicate charge), or `no_loss` (actual timing ruling). A standard
  trigger must account for one actual lost action before expiring; source
  does not decide repeated loss, review explicitly. Advanced first actual
  turn uses reviewed Stun `blocked`; subsequent paralysis may be
  `blocked` or `manual` actual DM ruling, not automatic paralysis math.
  `defer` records that the status timing has not reached an actual affected
  turn; no clock decrement. Count completed reviewed turns once when leaving
  actual turn; repeated turn ID cannot spend or count twice. Deliberately
  ending combat without affected-turn review retains clock; new combat clears
  old review IDs but retains unresolved duration/loss already recorded.
  Ordinary action, paid movement, prepared responses during confirmed
  incapacitation blocked; ambiguous out-of-turn response legality remains
  explicit reaction adjudication. Confirm actual turn boundaries; use undo
  rather than false turn navigation to correct an accidental advancement.
- **Sonic:** status buildup uses default advanced-incapacitating half outgoing
  Power (or actual supplied delivered amount); sensor threshold reference
  uses current effective status HP without spontaneously promoting severity.
  Unknown HP/eligibility gives unknown acoustic state. Standard Sonic or
  Deafened contributes two PP to existing named status summary; net Pressure
  remains DM-confirmed with counter-pressure/cap. At advanced trigger,
  one actual reviewed blocked Stun turn and separate persistent Deafened.
  No further Sonic condition while Deafened; direct physical Sonic damage
  remains separately adjudicated. Clearing buildup alone may restore acoustic
  threshold but not hearing; Deafened requires actual magical healing.
  Healing explicitly provides residual buildup and whether independent
  still-pending Stun ends or persists (unresolved healing edge); no implicit
  re-trigger. No automatic machine damage, healing amount or spending.

## Bridge and persistence

Existing authenticated `edit_encounter`, exact revision, preview_digest,
explicit approval, same UUID for identical retries:
`update_mystaria_advanced_status {token_id,method,inputs,reason}`:
- apply `{profile:erosion|lightning|sonic,application:{amount}|{power,delivery,incapacitating,critical},source,visibility}`.
- transfer `{destination:lightning|freeze,delivered_buildup,source,visibility,base_er:null|number}`.
- review_turn `{profile,mode:defer|loss|loss_manual|no_loss|blocked|manual,action_id:null|string}`.
  Only actual loss has a new action ID; loss_manual references prior
  classified expenditure or a previously resolved spent nonoffensive action.
- reduce `{profile,amount}`; clear_buildup/end_effect/remove_inactive `{profile}`;
  clocks `{profile,buildup_due_round,active_due_round}`; visibility
  `{profile,visibility}`; heal_sonic `{profile:sonic,remaining_buildup,stun_resolution:preserve|end}`;
  manualize `{profile,manual_effect,active_due_round}`.
Read DM state adds private `advanced_statuses` derived references only for
managed tracks. `changes.status_events`, `changes.advanced_statuses`,
action ledger and ordered journal preserve review receipts. Deterministic NPC
prefix allows only its exact NPC actor's `review_turn` operation; all status
contact, transfer, healing and counters use standalone reviewed operations
until exact linked-attack approval protocol is implemented. No arbitrary
player mutation or automatic player choice. Full JSON/bundle/undo preserves
all statuses and clocks; existing limited tactical PNG recovery drops native
status tracks as before (action forfeiture spending remains in action ledger).
Full saves are required for continuing these persistent effects. New optional
record/enum values need updated software, old saves remain loadable; PF
behavior unchanged. Player display of a shared Sonic effect says Deafened,
only when approved. General export privacy PR #50 remains deferred.
No live campaign, character sheet or canon writes. Windows/offline visual and
hosted MCP verification remain pending.

## Remaining

Air amplification/explosion and Hex MP drain rates, Toxicity, mental statuses
and other exception details require their approved sources, actual delivery
and any missing DM rulings. Exact Lightning repeat/immune/material response,
ER mitigation/rounding interaction and acoustic routing remain manual.

Verification: 231 Python and 59 Node tests pass, including synthetic authenticated
bridge/editor and PF regressions. JS module syntax and unique HTML IDs checked.
