# Named Mystaria turn effects

In **Statuses**, configure the matching active Burning, Freeze, or Jestercraft
Binding track under **Approved named effect**. This attaches the qualifying
mechanics to a track whose contact and severity the DM has already adjudicated.

- **Burning** is reviewed at the proper victim turn end. The tick is
  ceil(maximum ordinary Health / 3). It uses the existing eligible ordinary
  Health and Shimmer routing, with no emergency Break from a tick. Severity I
  then waits one proper turn, and severity II ticks every proper turn.
  Configure the first tick for the next proper turn end. A downgrade out of
  the victim's turn resets the phase to that next proper turn. On-turn changes
  and I-to-II upgrades pause for the DM's phase decision. Extinguish via the
  authorized status edits before advancing.
- **Freeze I** halves paid movement and contributes two Pressure Points before
  counters. **Binding I** preserves its actual chosen part through buildup and
  downgrade. A bound leg halves paid movement and contributes one Pressure
  Point. Other limb, speech and targeting restrictions remain visible to the
  DM when adjudicating the actual equipment and ability. Record net Pressure
  in the check preview after including eligible contributions and counters.
- **Freeze II and Binding II** block ordinary actions and paid movement through
  the action and movement validators. The DM may record legal recovery,
  forced displacement, and the initiative boundary. Overlapping halving
  effects require a DM movement ruling. The allowance entered in Movement is
  before these status restrictions.

Use **Next turn** for the proper initiative boundary. A Burning tick and turn
advance share an undoable revision, and the outgoing recap includes the tick.
A due clock, uncertain phase, unknown Health, or unresolved HP/Shimmer routing
halts automatic advancement. If the actor is incapacitated, confirm whether
it took a proper turn. After manually adjudicating a due tick, record the
ruling before advancing. Direct combat edits still support deliberate cursor
corrections. Existing holds and player-decision approval remain in force.

The bridge supports `set_mystaria_named_effect` with exact token/status IDs,
`profile`, `part`, `location`, `burning_next` and `reason`. For Binding,
supply the actual location and arm, leg, mouth or eyes. Other profiles use
null for part/location. Burning uses 1 or 2 proper turn ends or null pending
a phase ruling. The native advance supports optional `burning_proper_turn`
and `burning_manual_note`. Review `changes.turn_effects` before approving
the exact revision and preview digest. Turn receipts stay in the DM save.

Source is Codex `bd5f666a7c9f2ded604dd5310fb0b9a823e50d46`: Magical Media
November 22 “Puddle-fire extinction, Burning downgrade reset, Shimmer
absorption” and “Burning rounding, first tick and exclusive terrain states,”
the November 22 Freeze/Binding clarifications, and the current player
conditions guide. Named status effects beyond these profiles are adjudicated
through the existing status controls.
