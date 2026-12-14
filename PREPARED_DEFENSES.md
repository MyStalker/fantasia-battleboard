# Stage 5b — prepared defense and interrupt linkage

Authoritative source: Mystaria Codex C8 at
[public/players/combat.md, Prepare a defense before the result](https://github.com/MyStalker/mystaria-codex/blob/bd5f666a7c9f2ded604dd5310fb0b9a823e50d46/public/players/combat.md)
and [public/players/equipment.md, Shields and prepared defense](https://github.com/MyStalker/mystaria-codex/blob/bd5f666a7c9f2ded604dd5310fb0b9a823e50d46/public/players/equipment.md).
An active preparation spends actual actions on its owner's turn and declares
a narrow trigger before the incoming result. Equipment, coverage, mana, medium
and position must still permit the defense.

## At the table

1. On the defender's turn, propose a Prepare Defense action with its required
   cost, description and narrow trigger. Commit, then resolve the preparation
   itself. This spends the preparation action, not any later defense resource.
2. On a later attacker turn, commit an actual Quick or Full Attack. **Before**
   previewing/rolling the attack result, choose an earlier preparation in Actions
   → Prepared defense reactions. Confirm the observed trigger and eligibility
   in the reason. The exact attack is held. Opening a hold does not make a
   player-character reaction choice.
3. Adjudicate the defense at the table. For PCs, the player supplies the actual
   reaction decision. Record whether used/not used and the result, including
   any manual resource/condition edits separately under DM approval. The
   specific linked hold is released, leaving the original attack committed
   for resolution with the applicable defenses.
4. Continue only after all actual reactions are reviewed. The app cannot
   infer whether a preparation should fire, whether it is still valid, the
   precise legal coverage, mana cost, mitigation or a reaction that was never
   recorded. The original trigger and outcome stay in private saved state.

Only one pending reaction at a time. Multiple independently eligible prepared
defenses can be adjudicated sequentially **before** the attack result. Generic
hold-clear, attack transitions, advance, and removing a pending defender
cannot bypass the linked reaction. A recorded trigger is adjudicated once;
if a special preparation remains reusable or has a different duration, the
DM must adjudicate it manually rather than automatically use it a second time.
This is a software guard, not a new ruleset duration or eligibility rule.

## Commands

Existing authenticated `edit_encounter` with exact revision, preview_digest,
request UUID and explicit DM approval. Both operation types have
`dm_confirmed:true` when submitted locally.

```json
{"type":"trigger_mystaria_prepared_defense","token_id":"defender","preparation_round":1,"preparation_action_id":"guard","attacker_token_id":"enemy","attack_action_id":"strike","reason":"Observed declared trigger; actual equipment, position and eligibility confirmed"}
```

```json
{"type":"resolve_mystaria_prepared_defense","token_id":"defender","preparation_round":1,"preparation_action_id":"guard","outcome":"used","player_decision_complete":true,"reason":"Player selected the eligible defense; actual effect adjudicated"}
```

The preview reports `changes.prepared_reactions` before/after records and
action events. The exact attack ID, attacker round, defender preparation
record, trigger and adjudicated outcome persist. The optional reaction
record extends the existing Mystaria action ledger: old saves need no
migration; older binaries unaware of the new record cannot open a newer
save containing a reaction. Existing Pathfinder behavior is unchanged.
Recovery snapshots retain linkage but use generic placeholder text for
private trigger/outcome notes. The separate deferred player PNG metadata
privacy audit is not resolved here.

Initial scope is prepared reactions to committed attacks; environmental/fall
reactions, passive defenses and unusual triggers remain supported by existing
manual controls and generic decision holds. Automatic defense effects and
expiration, Windows visual checks and hosted bridge deployment remain open.

Verification: 158 Python and 46 JavaScript tests pass, plus module syntax check.
