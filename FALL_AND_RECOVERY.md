# Stage 5e — Mystaria uncontrolled falls and Hero HP knockout

## Approved rule source

Pinned current Codex main `bd5f666a7c9f2ded604dd5310fb0b9a823e50d46`:
[22_Combat_Endurance_and_Shimmer_Guard.md, November 26 — AUTHOR APPROVED:
falling damage and Hero knockout recovery](https://github.com/MyStalker/mystaria-codex/blob/bd5f666a7c9f2ded604dd5310fb0b9a823e50d46/22_Combat_Endurance_and_Shimmer_Guard.md#november-26-2026--author-approved-falling-damage-and-hero-knockout-recovery),
and its November 22 complete damage calculation rounding rule.
[Current player health guide](https://github.com/MyStalker/mystaria-codex/blob/bd5f666a7c9f2ded604dd5310fb0b9a823e50d46/public/players/health.md)
explains the same mechanics. No old wound/Impact/SPD rules or experimental
Lab formula used.

- Effective uncontrolled fall H (feet), after actual lawful catch/cushioning:
  `min(1500, 3 × max(0, H − 10))`. If the DM confirms sufficiently deep
  water, subtract 100 after cap, minimum zero. Floor final HP damage after
  the complete calculation. No armor, ER, critical or generic save.
- An intact dormant Hero Guard rescues against falling damage reaching the
  ordinary emergency threshold **or maximum ordinary Health**, including
  the small gap below the normal combined threshold. Set ordinary Health
  and Shimmer to zero, break the Guard, leave the Hero prone, unconscious and
  helpless. The HP-related knockout count increments. Ordinary emergency
  Break still negates the whole ordinary hit without a knockout.
- Known ordinary Health and active-reserve damage use existing safe routing.
  Zero ordinary Health with intact reserve protecting the Hero is not a
  knockout. Activation overflow, active reserve exhaustion, general death
  and ongoing hazards to an unconscious creature remain DM adjudications.
- For general HP defeat, use the explicit DM-confirmed survival/knockout
  operation after ordinary Health and actual Shimmer protection are
  exhausted. This does not infer death rules or classify unrelated Sleep.
- First HP knockout after qualifying long rest: one hour; healing to
  ceil(25% maximum ordinary Health) wakes early. Repeat: eight hours,
  no early awakening. Natural waking if alive sets HP to at least
  ceil(10% maximum ordinary Health), retaining existing healing. A
  qualifying long rest resets the count; unconscious time is not rest
  and does not restore Shimmer or mana.

## DM workflow

Combatant → **Falling damage and HP knockout**. Select actual effective falling
distance and explicitly confirm the water qualification; review calculation,
routing, resource changes and clock before applying. This command does not
move the token or confer a rescue/prepared defense. Use ordinary manual/forced
positioning for actual final placement and record actual ability, timing and
resource consequences independently. If the current guard/HP state or knockout
count is not known, or the impact needs a death or overflow ruling, automatic
preview marks the ruling and apply refuses. Manual calculation mode records
the formula only; use existing adjudicated resource/condition edits for the
outcome. Record known prior knockouts and conscious state in Combatant first.

HP knockout is flagged separately from generic unconsciousness using the
optional `hp_knockout` marker. Automatic knockout records a dedicated condition
label; a fall also adds Prone. Recovery removes only the generated HP-knockout
label, leaving Prone and unrelated conditions intact. The marker and validated
clock/count persist in full saves. Older saves without the flag have not been
silently classified; a DM may explicitly adopt/correct a known HP knockout
using the resource editor.

For healing/clock advancement, supply actual ordinary healing and elapsed
knockout hours, with DM-confirmed survival and eligibility for HP-knockout
awakening (other concurrent incapacitating effects require manual adjudication).
The operation applies the supplied healing before the stated elapsed time, up
to ordinary maximum, and evaluates awakening. Use it for healing while this
marker is active; the single-pool health-increase operation refuses that case
to avoid silently missing the first early-wake threshold. Exact past timing
of healing versus awakening requires separate ordered operations. No initiative,
Shimmer Break clock, MP, sleep or drowning consequence is advanced implicitly.
Record a qualifying long rest separately to reset the count; the other
adjudicated sleep benefits remain independent. A recorded unconscious actor
cannot take paid movement, commit ordinary actions or use a prepared defense.

## MCP

All through existing authenticated `edit_encounter`, preview, exact digest,
revision and DM approval. Inputs:

```json
{"type":"resolve_mystaria_fall","token_id":"hero","inputs":{"uncontrolled_ft":114,"deep_water":false,"damage_mode":"automatic"},"reason":"DM confirmed actual effective fall and landing"}
```

```json
{"type":"record_mystaria_hp_knockout","token_id":"hero","inputs":{"alive_confirmed":true},"reason":"DM adjudicated surviving defeat after exhausted Health and Shimmer"}
```

```json
{"type":"recover_mystaria_hp_knockout","token_id":"hero","inputs":{"healing_hp":78,"elapsed_hours":0,"alive_confirmed":true},"reason":"DM confirmed actual eligible healing and survival"}
```

```json
{"type":"reset_mystaria_knockout_count","token_id":"hero","inputs":{"qualifying_long_rest":true},"reason":"Qualifying long rest completed; other effects recorded separately"}
```

`changes.recovery_events` reports the calculation, route, before/after
Health/Shimmer/Guard and knockout count/clock; `awaiting_ruling` blocks
automatic apply. Complete receipt persisted in private full-save revision
journal and covered local handoff. Prior saves without the optional marker
or receipt log remain readable. Older application versions need updating
before opening new saves containing the new fields. Existing recovery PNG
metadata policy is unchanged; full private save retains receipts.

## Remaining boundaries

No inferred deep-water depth standard, rescue action/MP cost, automatic
hazard/drowning/death, other surface modifier, Shimmer activation overflow,
general exhaustion/survival, mixed impact or falling-object collision
automation. All remain table rulings or separately sourced follow-ons.
No live campaign or character writes. Windows browser visual and hosted
adapter verification remain pending.

Verification: 189 Python and 51 Node tests pass, including authenticated
loopback fall preview/approval, offline editor healing preview/commit,
save/reload, no mutation of the separate Pathfinder instance, and no
prepared defense while unconscious. All browser modules pass syntax checks;
HTML IDs are unique. No live data or canon files changed.
