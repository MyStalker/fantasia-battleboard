# Stage 6a — deterministic reviewed NPC sequences

This source extends the authenticated, encounter-bound DM bridge without
changing the PF1e `run_combat_turn` operation or the Portia campaign workflow.
Use `execute_mystaria_npc_sequence` in the Mystic encounter adapter. It accepts
a bounded **deterministic prefix** of the approved plan (up to eight steps /
40 compiled operations). No native Windows tunnel has been refreshed by this
change.

1. Read the private state and current revision. Match exact stable token IDs,
   current round, initiative and action commitments. Every acting token must
   be explicitly classified `player_character:false`, not unknown or a PC.
   Initialize any existing untracked turn with the standalone DM editor.
2. Plan each NPC step up to, and not beyond, the next player decision. Review
   movement/path, reach/targeting, actual dice and damage, equipped defenses,
   declared triggers and reactions. `reaction_review` is a required DM review
   rationale, not a substitute for actual table information. Include known
   pause boundaries; never infer a PC's reaction. If dice are not yet known,
   use the existing roll/adjudication workflow rather than inventing outcomes.
3. Preview the exact steps with `preview_only:true`. No state mutation or
   random roll. Inspect ordered action events, resource deltas, attack and
   maneuver results, prepared reaction changes and resulting boundary.
4. Obtain one DM approval. Submit identical steps, request UUID and base
   revision, with `dm_confirmed:true` and the returned `preview_digest`.
   All operations validate again, including each active NPC and round, action
   budget, pending action/hold, Burning end-turn hooks and initiative
   advancement. A changed or stale plan rejects; no partial batch is saved.
5. Report the consolidated results once. The next actor is returned in
   `next_boundary`, alongside the applied revision and changes. A final
   non-advancing step may leave a committed action or a newly opened decision
   or prepared reaction hold, which must be resolved outside the sequence
   before proceeding. A step may not clear a hold or take a PC's decision.

Each step contains `actor_token_id`, `round`, `operations`, `advance` (boolean)
and `reaction_review` (DM explanation). Optional `burning_proper_turn` and
`burning_manual_note` are the existing explicit end-turn rulings, only with
advance true. Allowed operations: actor's action proposal/transition, paid
movement commitment and movement, actor's explicit displacement, own resource
adjustment, and existing direct attack/maneuver resolver on a DM-confirmed
target. A final non-advance step can open an exact actor decision hold or
link a prepared reaction to the current attack. Arbitrary map edits, PC
voluntary resource/action choices, initiative rewrites, removal and generic
hold clearing are rejected. No automatic status/terrain or new combat rules.

Example pass and pause:

```json
{"request_id":"a50ebeb0-e4f5-4c73-9d41-67de32b84ade","expected_revision":21,
 "preview_only":true,"steps":[
 {"actor_token_id":"guard1","round":3,"operations":[],"advance":true,"reaction_review":"DM reviewed pass; no pending reaction"},
 {"actor_token_id":"guard2","round":3,"operations":[{"type":"set_mystaria_turn_hold","token_id":"guard2","hold":"Await player reaction","reason":"DM identified reaction boundary"}],"advance":false,"reaction_review":"Stop here for the player decision"}
 ]}
```

## Reliability and limitations

The sequence is compiled to the existing checked engine batch, with guards
before and after each step, and saved as one atomic revision/undo unit. Each
initiative boundary is still captured by the existing recap mechanism, and
the action ledger records each reviewed step. Review includes the exact
ordered inputs. Existing bounded bridge request history returns the applied
revision on identical retries; request IDs are not durable indefinitely,
and duplicate receipt retrieval does not re-return the full earlier diff.
Reread private state and the original event logs. No retry rerolls or double
damage. Do not run a new UUID merely because an original request timed out.

This original fixed-prefix tool is not the conditional executor; see
[Stage 6c conditional/resumable plans](RESUMABLE_NPC_PLANS.md) for that separate tool. For this original endpoint, a new unexpected
reaction or invalidated target discovered during preview requires a revised
prefix. There is no live pause/resume through a stochastic branch, unified
unbounded mechanical event cursor or automated campaign handoff yet. Do not
use this tool to bypass the table's PC agency or the existing Portia/Slate
namespace separation. Exports are unchanged and private metadata filtering
remains separate.

Synthetic acceptance: two resolved NPC attacks before PC boundary; one
revision, safe undo, exact retry, PC rejection, stale and wrong encounter
rejection, auth, no PF sequence, pause and hold guard, and arbitrary mutation
rejection.

Verification: 163 Python and 46 Node tests pass, including authenticated loopback execution and exact request retry.
