# Mystaria action economy and initiative — Stage 4A

The **Actions** tab and native initiative controls are available only in tagged
Mystaria encounters. Pathfinder's initiative, turns, tokens, and action handling
are unchanged. No schema-version migration of existing saves or live deployment.

## Source and scope

Current additive HP/d20, Mystaria Codex
`bd5f666a7c9f2ded604dd5310fb0b9a823e50d46` (C8).
From `DM_Quickstart_Index.md`, see:

- `22_Combat_Endurance_and_Shimmer_Guard.md`: November 27 “Universal attack
  commitment and tile-based smoke” and “Unified Accuracy, Agility and derived
  Poise,” read with December 12 C8. Two actions, one offensive action, Agility
  for initiative. No pre-d20 SPD or old attack multipliers used.
- `35_Magical_Media_and_Contests.md`: November 27 “Offensive casting and
  martial techniques,” including the eligible minimum-one-MP rule and
  downward rounding; also `public/players/magic.md`, “Channels, implements,
  and media.” The applicable limit may be different per craft/ability.
- `public/players/combat.md`: “Your turn,” “Prepare a defense before the
  result,” “Movement and escape,” and “Handling items.” Hostile status
  attempts spend the offensive commitment even without damage; misses,
  cantrips, enchantments and weapon attacks do not get a second attack.

| Commitment | Actions | Attack | Applicable Channel Limit |
| --- | ---: | ---: | ---: |
| Quick Attack | 1 | −2 once | Half, rounded down; eligible one-MP minimum with positive applicable cap |
| Full Attack | 2 | No commitment modifier | Full |
| Ordinary movement | local ruling | — | — |
| Dash | 1 | — | — |
| Double Dash | 2 | — | — |

The commitment does **not** change inherent ordinary weapon damage. An optional,
DM-supplied applicable full Channel Limit gives a per-action cap preview;
unknown stays unknown. This is not spell eligibility, personal/supply authority,
mana spending, equipment throughput, or a shared-turn throughput resolver.
Nonoffensive items, preparation and other actions use the DM-supplied known
cost (1 or 2 here); this does not authorize an arbitrary technique.

## DM workflow

1. In **Initiative**, record a manual score, or enter a d20 result (Dice dialog
   or at-table roll), Agility, and any initiative-only modifier. Native roll
   command records d20 + Agility + modifier and the breakdown. No automatic
   agility derivation, roll construction from a sheet, or tiebreaker. Use the
   order arrows for exact ties or a deliberate DM reorder, or confirm the
   displayed order directly; review
   reinforcements and their placement manually.
2. **Start combat** creates the first tracked turn, with round and active actor.
   For an existing started save, **Actions → Adopt existing turn** records
   already-spent nonmovement actions and explicitly classifies prior offensive
   commitment. Existing movement counters are preserved. No historical attack
   classification is inferred. Subsequent turns open automatically unless
   a pre-upgrade turn has prior movement-counter spending to classify.
3. Commit ordinary/Dash/Double Dash in **Movement**, or **Propose** an action
   in **Actions**. A proposal doesn't spend. **Commit** spends once. Movement
   and nonmovement actions share the same budget in both orders. Movement's
   other-actions value mirrors the action ledger and cannot bypass it. A
   position correction or forced displacement is not paid movement.
4. **Resolve**, **Interrupt**, or **Cancel** with a DM note. An interrupted
   action can resume, resolve or cancel; resume never spends twice.
   Cancellation before commitment is free; after commitment the allocation and
   offensive slot remain spent. No universal refund is inferred. Use Undo for a
   mistaken entry. Manual Resolve only records the outcome; apply separate
   DM-approved Health/resource/condition edits as appropriate.
5. To prepare defense, declare a specific trigger with a lawful cost before
   committing it. Resolving the preparation records it, not an automatic
   defense when triggered. Use **Hold turn** for an unresolved player decision
   or required reaction, and explicitly clear it when settled.
6. **Next turn** advances one combatant in the saved order, wraps the round and
   closes the old turn, recording the normal recap boundary. Pending proposals/commitments, interruptions, or holds
   prevent Next, direct turn changes, and Ending combat. The native advance
   requires explicit player-decision completion for a player-controlled actor.
   Advance or deliberately end before removing/retiring the tracked active
   actor; this avoids losing the initiative cursor. Closed turns retain their
   spending; use Undo instead of navigating back to spend again.

## Revisioned operations

All require a DM-confirmed, revision-bound command. On the authenticated bridge,
preview the exact batch, take DM approval, and apply with the returned
`preview_digest` and request UUID. Retries of identical approved requests are
idempotent. No PF turn/attack resolver is used.

- `begin_mystaria_action_turn {token_id,prior_actions,prior_offensive_attack,reason}`
- `propose_mystaria_action {token_id,action:{id,kind,cost,description,trigger,full_channel_limit,minimum_one_mp}}`
  with kinds `quick_attack`, `full_attack`, `prepare_defense`, `item`, `other`;
  trigger is null except for preparation, full limit is null if unknown or
  nonoffensive. Action ID is stable within the round/actor.
- `transition_mystaria_action {token_id,action_id,status,reason}`: allowed paths
  proposed → committed/cancelled; committed → interrupted/resolved/cancelled;
  interrupted → committed/resolved/cancelled.
- `set_mystaria_turn_hold {token_id,hold,reason}`: text to hold, null to clear.
- `advance_mystaria_turn {token_id,player_decision_complete,reason}`: exact
  currently active token or null to start. Resolve ties using explicit order.
- `record_mystaria_initiative {token_id,d20,agility,context_modifier,reason}`.
  Ordinary manual initiative score remains an override.

Direct DM `set_combat` remains for explicit correction, order, and ending
combat. It cannot leave a pending/held tracked turn; remote Mystaria combat
changes need preview and digest. Use native advance for routine forward turns.
The operator must record the player's actual decision; neither this editor nor
bridge chooses for a PC.

Optional `mystaria_actions` saves bounded per-round/actor records, hold and
closed states, and 128 recent ordered mechanical events. New turns never
reinitialize an existing round/actor's record. DM read exposes current budget
and recent event; DM state and bundles retain the full retained record. Undo is
snapshot-based, not a future durable sequence cursor. Recovery PNGs preserve
numerical spending and blockers but replace new descriptive action/hold/trigger
text and omit the new log. Existing embedded tactical recovery is **not**
sanitized; player export metadata filtering stays deferred (PR #50).

## Not part of this stage

The [direct physical attack resolver](DIRECT_ATTACKS.md) extends this stage.
Special attacks, status/Pressure automation, actual mana and shared channel
usage, ability-specific action exceptions, automatic
prepared-defense triggers and expiry, start/end-of-turn effects, and coordinated
sequence execution remain separate. Ordinary movement timing and diagonal metrics
remain DM-configured. No automatic decisions for players, no automatic KO
initiative skip, and no canon edits. Windows/browser visual smoke and live MCP
deployment remain separate from source verification.
