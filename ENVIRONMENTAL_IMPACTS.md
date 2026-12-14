# Stage 5f — Falling-object impact, area collapse and Buried

## Current rule source

Pinned current Codex `bd5f666a7c9f2ded604dd5310fb0b9a823e50d46`:
[Combat, November 26 — AUTHOR APPROVED: collapse hazards, Buried status and kinetic uprooting](https://github.com/MyStalker/mystaria-codex/blob/bd5f666a7c9f2ded604dd5310fb0b9a823e50d46/22_Combat_Endurance_and_Shimmer_Guard.md#november-26-2026--author-approved-collapse-hazards-buried-status-and-kinetic-uprooting).
That approval and its [Orbcraft cross-reference](https://github.com/MyStalker/mystaria-codex/blob/bd5f666a7c9f2ded604dd5310fb0b9a823e50d46/40_Kobold_Technology_and_Orbcraft.md#november-26-2026--author-approved-collapse-hazards-buried-status-and-kinetic-uprooting)
supersede the earlier unresolved half-terminal-height/collapse directions.
See the November 26 Tractor Beam catalogue for the raw collision
`max(20, 2 × actual colliding surface AR)`; see [combat](https://github.com/MyStalker/mystaria-codex/blob/bd5f666a7c9f2ded604dd5310fb0b9a823e50d46/public/players/combat.md) and
[conditions](https://github.com/MyStalker/mystaria-codex/blob/bd5f666a7c9f2ded604dd5310fb0b9a823e50d46/public/players/conditions.md)
for current teaching descriptions. No pre-d20 formulas or Lab experiments used.

## Impact procedure

The **Impacts** panel previews:

* Aimed individual: actual committed Quick/Full Attack, actual d20 and
  pre-Pressure Agility, effective Attack before commitment/drop penalty.
  Height bands: 10–<250 ft ×1, 250–<510 ft ×2 and −2 Attack, 510+ ft ×4 and
  −4 Attack. Apply the normal commitment modifier and ordinary direct attack
  hit/miss (including natural 1/20), but **no collision critical**, AP or ER.
  Target AR subtracts from multiplied collision raw damage. A miss has no
  damage or Burial against that creature.
* Aimed large area: the same velocity/commitment modifier supplies the
  DC (10 + modified Attack). Each exact affected creature gets a single
  actual qualifying Reflex check using the supplied pre-Pressure Reflex
  and DM-confirmed net Pressure. A qualifying area check succeeds on
  d20 + adjusted Reflex ≥ DC; no individual direct attack or critical
  confirmation per victim. The whole area resolves its one committed
  offensive action once. A successful check does not automatically imply
  an available escape or cover.
* Natural collapse: DM-specified hazard DC and per-creature actual raw
  impact, not automatic aimed-drop or terminal-velocity assumptions.
  Subtract supplied applicable AR. No offensive action spent. A DM-confirmed
  ineligible active check has no d20/Reflex roll and receives full applicable
  impact.
* Actual successful reachable escape/sufficient cover prevents damage and
  Burial. Successful ordinary cover halves both after applicable armor.
  Failure receives full consequences. Review actual ability to reach
  safety/cover, creature footprint, speed, path and constraints before
  selecting a benefit. This operation **does not move tokens** or assume a
  free movement expenditure; record the real resulting position separately
  under the DM ruling. An incapacitated victim cannot freely escape, and an
  unconscious victim cannot actively make an ordinary Reflex avoidance check.

For aimed drops the **falling participant's ordinary fall damage is calculated
separately** in the receipt at the stated distance with its own actual water qualification.
Review any actual additional cushioning/landing before applying the participant's
separate fall damage. Do not
also apply victim collision damage to that participant. A listed falling
token is rejected as a struck victim. Use the existing fall resolver
for a falling character, or DM-adjudicated structural damage for an object.
Exact object destruction/support/collapse triggers and collateral impacts
remain open, so the operation does not resolve object breakage mechanically.
A missed drop still falls somewhere; DM chooses actual impact elsewhere.
This is a tabletop rules calculation, not a physics simulation.

For automatic routing apply known ordinary damage routes including ordinary
emergency HP Break, not fall-specific rescue on the struck victim. Any
unresolved automatic route blocks the **whole** previewed application
(no partial damage or attack resolution). Manual mode records the adjudicated
attack/check calculation and resolves the committed action but does not
automatically change resources. Actual ongoing hazards to unconscious
characters and uncertain overflow/exhaustion still need DM adjudication.

## Actual Buried restraint

Preview impact first. If the actual result leaves restraining material,
the receipt calculates a **Burial candidate** for each victim according to
scale Minor/Substantial/Room/Building/Monumental (100/300/750/1500/3000),
Thin/Medium/Dense (×0.5/1/2), and actual cover. Pure impact need not restrain
anyone. No status spell scaling, incapacitation multiplier, critical or
ongoing crushing damage. Fractions in environmental buildup are preserved.

Use the Buried form after confirming the actual restraint, source and
effective status HP H snapshot (ordinary current HP, Hero minimum 25% max;
exclude Shimmer). **Impact and Burial are deliberately separate reviewed
operations** because simultaneous timing and rounding remain open. The
manual H field displays the last confirmed H or a candidate based on known
ordinary Health, not an inferred threshold timing ruling.

Dedicated persistent environmental track: 1× H Buried I, 2× H Buried II.
No three-round clock and no automatic expiry while actual debris remains.
Existing status badge visibility respected. New qualified restraint can add
buildup. Health loss alone does not change severity. If a changed threshold
would promote severity during reduction, or reduce tier on new application,
the app requires a reviewed threshold correction rather than guessing.

* Buried I: half movement, two Pressure Points (include these in DM net
  Pressure; existing overlap/counter-pressure/cap apply), ordinary actions
  as actually legal.
* Buried II: immobile and no ordinary actions/prepared defense; dedicated
  self-struggle still allowed when conscious and otherwise eligible.
* Struggle: one tracked nonoffensive action, max(1, 2 × supplied effective STR).
  An actual second action may struggle again; no automatic roll, MP or AR
  subtraction. Does not grant actions while independently incapacitated.
* Eligible current ally: one tracked rescue action reducing by 0.5 H at I
  or 0.25 H at II; confirm actual material clearance, reach and choice.
* Actual victim attack on debris below II: apply supplied actual post-armor
  damage reduction after the lawful attack was adjudicated. Other actual
  clearance (destruction, legitimate spells/gadgets, outside rescue)
  requires DM-supplied attributable buildup reduction and actual prior
  action/resource adjudication. No fabricated debris HP, blanket dispel or
  free action. Reduce below thresholds to remove penalties; physical rubble
  can remain. Leave a zero/lesser persistent track available for review.
* Optional conscious eligible Hero's Buried II status Break: explicitly
  sacrifice still-intact dormant Guard and reduce to the last reviewed 1×H,
  ordinary Health and knockout count unchanged; independent Break timing
  retained. No second Break if impact consumed or activated Shimmer.

Actual activation timing, threshold measurement and application order must be
reviewed before both effects; the app does not infer or perform a second
Guard Break. No automatic suffocation, detachment, structural HP or
kinetic capacity simulation. A previous manual Buried track can remain
historical but must be reconciled before dedicated application. Generic
spell buildup, arbitrary clocks and generic clear/ending commands cannot
silently change a managed environmental track.

## MCP reviewed commands

Through `edit_encounter`, exact revision, preview digest and DM confirmation.
Example aimed area, artificial board-only stats:

```json
{"type":"resolve_mystaria_environmental_impact","actor_token_id":"caster","action_id":"committed-drop","falling_token_id":"debris","inputs":{"mode":"aimed_area","fall_ft":250,"surface_ar":30,"object_deep_water":false,"attack_bonus":5,"hazard_dc":null,"damage_mode":"automatic","targets":[{"token_id":"victim","d20":15,"defense":5,"net_pressure":0,"can_check":true,"armor":20,"natural_raw_damage":null,"outcome":"cover","debris":{"scale":"room","density":"medium"},"eligibility":"DM confirmed actual reachable ordinary cover"}]},"reason":"DM confirmed lawful drop/footprint and actual defense choices"}
```

Natural area: null actor/action/fall/surface/water/attack, explicit hazard DC
and per-victim natural raw damage. For ineligible active avoidance use false
`can_check`, null d20/defense/net_pressure and full outcome. Individual aimed
uses attacker d20, pre-Pressure target Agility and full/miss. Area uses target
d20 and pre-Pressure Reflex; full/escape/cover/strong_cover. Each victim ID
occurs once; no participant double-counting. `changes.environmental_impacts`
includes receipt and `awaiting_ruling` flag.

```json
{"type":"apply_mystaria_burial","token_id":"victim","inputs":{"scale":"room","density":"medium","protection":"cover","effective_hp":200,"source":"Actual trapping debris","visibility":"dm"},"reason":"DM reviewed actual material, cover and H timing"}
```

```json
{"type":"counter_mystaria_burial","token_id":"victim","inputs":{"method":"struggle","effective_hp":200,"action_id":"struggle1","effective_str":30,"player_decision_confirmed":true},"reason":"Player chose lawful struggle"}
```

Other counter methods: `ally_rescue` takes effective_hp, actor_token_id,
action_id, player_decision_confirmed; `debris_damage` and `material_cleared`
take effective_hp and actual amount. `break_mystaria_burial` takes inputs
`{player_decision_confirmed:true}`. Actual status changes are logged in
`changes.status_events`, resource changes and spent actions through existing
reviews. All records preserved in full save/reload, revision journal and
covered local handoff. Player label only when enabled. The previous deferred
PNG recovery/privacy boundary is unchanged; older versions cannot read new
optional receipt/track fields. No real data, source sheet or canon edits.

Windows visual/hosted MCP verification and structural/environmental balance
remain pending.

Verification: 200 Python and 54 Node tests pass; all JS modules pass syntax checks, HTML IDs are unique, synthetic bridge/editor and PF regression checks pass.
