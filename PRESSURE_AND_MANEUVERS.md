# Mystaria Pressure and control maneuvers

In **Actions**, commit the appropriate Quick or Full action. The shared
resolution form previews a direct attack or control maneuver against the
selected combatant. Use one d20 and the effective Attack appropriate to the
actual means of control.

## Pressure in a check

Enter the DM-adjudicated net Pressure after credible opposing sources and
counter-pressure. Every point up to three applies −2 to direct evasive
defense and Reflex. The receipt shows net and effective points, adjusted
Agility, optional adjusted Reflex, and whether net Pressure causes Trapped.
This is contextual to the current check. The DM accounts for positioning,
counter-pressure, and eligible passive shields. A blank net value uses the
entered Agility as already adjusted for the situation. Enter zero to explicitly
record no net Pressure.

When entering net Pressure, supply Agility and any Reflex modifier *before*
that Pressure. The optional Reflex value previews the resulting modifier for
the DM's applicable check. Enter other eligible contextual modifiers before
Pressure. Ordinary direct attacks use the adjusted Agility for the defense
and reuse the same snapshotted values on critical confirmation.

## Control checks

Choose grapple, trip, shove, disarm or pin. State the actual means, eligible
target and legal reach. The DM enters effective Attack, Agility and Poise.
Use a single attack check against `10 + max(Agility, Poise)`, choosing the
higher value after applying Pressure to the evasive Agility side. Poise keeps
its supplied value under the rule that Pressure affects Evasion and Reflex.
Quick applies its −2 Attack once. Ordinary natural 1 and 20 hit rules apply
to the check. The maneuver has one roll and the receipt records its success
or failure.

A successful preview requires an actual DM-adjudicated outcome before
confirmation. Enter the effect, preview again, and confirm. You can optionally
add a DM-provided condition label to the target in the same revision. On
failure the committed action resolves with no effect or label. On success a
label of the same name already present is preserved. Labels have the board's
existing condition visibility and manual removal controls. Use the existing
controls for actual token displacement, equipment changes and special
conditions. Reach, wards, timing, duration, ongoing restraint and escape are
table adjudications for this slice.

## Bridge receipts and rules references

The edit operation `resolve_mystaria_maneuver` accepts exact
`token_id`, `action_id` and `target_token_id`, the `maneuver` name,
`inputs:{d20,attack_bonus,agility,poise,net_pressure?,reflex?}`, and
`eligibility` text. Use null for `outcome` and `condition` when absent.
Supply an outcome for a successful check and an optional condition label.
Preview through authenticated edit_encounter, review `changes.maneuvers`,
and apply the approved batch with its digest and current revision.
`awaiting_ruling` means a successful check still needs its outcome. Existing
turn and reaction holds suspend the preview and commitment. Receipts record
one result per spent offensive commitment and undo with that revision.
Maneuver roll and adjudication notes stay in the DM event log. A chosen token
condition follows the existing visibility controls.

Either original or typed direct-attack inputs may include `net_pressure` and
optional `reflex`. Old requests and saved receipts use their prior shape.
The check's pressure data stays private. Existing PNG recovery keeps its
previous metadata policy, with the new maneuver receipts omitted.

The authoritative Codex is `bd5f666a7c9f2ded604dd5310fb0b9a823e50d46` (C8).

- `22_Combat_Endurance_and_Shimmer_Guard.md`, November 27 “Unified Accuracy,
  Agility and derived Poise” and “Universal attack commitment and tile-based
  smoke,” establish the applicable attack and higher-of defense, and Quick/Full.
- `35_Magical_Media_and_Contests.md`, the reaffirmed global Pressure rule after
  Freeze and Binding, gives the cap, Evasion/Reflex effects, and Trapped.
- `public/players/combat.md`, “Making a physical attack,” “Maneuvers, Reflex
  and initiative,” and “Pressure and positioning,” gives the natural-die
  overrides, one-roll control check, and passive defense qualification.
