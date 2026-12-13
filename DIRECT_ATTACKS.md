# Mystaria direct physical attacks

The first Stage 4B slice resolves one committed Quick or Full direct physical
attack. The DM supplies legal targeting, actual effective Attack and Agility,
final raw damage, applicable covered armor, fixed AP, and the d20 results. The
Combatant inspector can supply known starting values. Review situational
modifiers, coverage, readiness and the target before confirming.

## Calculation

The owning sources are the Codex at
`bd5f666a7c9f2ded604dd5310fb0b9a823e50d46` (current C8):

- `public/players/combat.md`, “Your turn” and “Making a physical attack,”
  read with Combat November 27 universal attack commitment and unified
  Agility. Applies Quick's −2 once and uses defense 10 + actual Agility.
- `public/players/combat.md`, current natural-1 and natural-20 rules. Natural
  1 misses, natural 20 hits and threatens. The second die uses the same total
  Attack modifier and defense. Natural 1 fails confirmation and 20 succeeds.
- `public/players/health.md`, “Resolving damage” and “Hero Shimmer Reserve.”
  Remove fixed AP from applicable armor with a floor of zero. Subtract the
  resulting armor from final raw damage with a floor of zero. The November 22
  additive calculation order retains complete-calculation rounding down and
  doubles post-mitigation damage on confirmation. C8 effective armor enters
  as a DM-supplied value, including any approved fractional contribution.
- `22_Combat_Endurance_and_Shimmer_Guard.md`, November 22 Shimmer Guard and
  sleep corrections, current HP/d20 boundary and December 12 C8. Ordinary
  Health first, exact exhaustion activates a known intact dormant reserve,
  and an intact dormant emergency Break negates the complete triggering hit.
  Stage 3 supplies the shared reserve operations.

Use the **Actions** panel to commit Quick or Full. Enter the dice and effective
values under **Resolve a direct physical attack**. **Preview calculation**
shows hit/confirmation totals, armor after AP, post-armor and critical damage,
and projected Health and Shimmer changes. Approve the exact reviewed revision.
A confirmed attack writes the breakdown, spends the existing commitment once,
and resolves the action with its damage in the same revision.

## Health and Shimmer routing

Safe automatic routes include ordinary damage that leaves positive Health,
exact Health exhaustion that activates a known intact reserve, partial damage
to a known active reserve after ordinary Health exhaustion, and approved
ordinary-hit emergency Break. The emergency check uses final post-mitigation
damage including a confirmed critical. It preserves ordinary Health and uses
the existing Break timer. Zero-damage hits and misses resolve with no resource
change.

A hit carrying excess through reserve activation stays committed for the DM.
The same pause applies to unknown/inconsistent resources, knockout boundaries
and reserve exhaustion. In those cases preview shows the result and the reason
for pausing, without spending Health or Shimmer. Record the DM adjudication
with manual routing and use the Combatant resource controls for the approved
changes. A remote batch may record the adjudication and explicit pool changes
atomically. Health reaching an ambiguous threshold leaves initiative and
knockout state under DM control.

## Bridge and persistence

`resolve_mystaria_direct_attack` uses exact `token_id`, `action_id`, and
`target_token_id`. Supply `inputs:{d20,confirmation_d20,attack_bonus,agility,
raw_damage,armor,armor_penetration}`, `damage_mode:automatic|manual`,
`reason`, and DM approval. Use null for the confirmation die except for a
natural 20. The authenticated `edit_encounter` preview returns
`changes.direct_attacks`, including an `awaiting_ruling` flag. A flagged
automatic proposal cannot commit. Re-preview a changed choice and use its
digest with the same request UUID. Revisions and the committed-action check
protect retry and duplicate damage. A turn hold or interruption must be
settled first.

The DM state keeps 128 recent attack receipts, including the dice,
calculation, routing and before/after pool values. Save/reload, undo, recap
snapshots and portable bundles retain their applicable records. Player visual
projection and tactical PNG metadata omit the new attack receipts. Existing
tactical recovery metadata privacy remains deferred under PR #50.

Follow-on Stage 4B work includes applicable magical/hybrid defenses, special
maneuvers and statuses, and further approved damage-routing interactions.
Geometry, legal reach and actual defenses remain DM-adjudicated for this
slice. Windows visual checks and a live MCP deployment require a release
environment.
