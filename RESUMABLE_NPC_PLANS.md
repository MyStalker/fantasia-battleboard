# Stage 6c — reviewed conditional/resumable NPC plans

The existing deterministic `execute_mystaria_npc_sequence` is unchanged.
`execute_mystaria_npc_plan` is a separate authenticated, encounter-scoped
tool on the checked local bridge. It adds a bounded first-match plan, a
saved cursor, and consolidated mechanical results. It does not define new
Mystaria combat mechanics. All selected operations go through the existing
action, movement, direct attack, maneuver, status and initiative validators.

## Workflow

1. Read private state, exact revision, initiative, actor IDs and pending
   reactions. Explain actual targeting, reach, costs, declared triggers,
   supplied dice and the DM's reaction review for each alternative. Plan
   only the NPC actions within the current approved scope, ending at the
   next meaningful player decision.
2. Preview a new plan with a UUID `plan_id`, a distinct UUID `request_id`,
   exact `expected_revision`, `steps` and `preview_only:true`. A step
   has an exact `actor_token_id`, `round` and ordered `alternatives`.
   Each alternative includes `when` (AND predicates), `operations`,
   `advance`, `reaction_review`, and optional existing Burning rulings.
3. Review the actual selected prefix, all explicitly listed alternatives,
   calculated results, `checkpoint.next_step`, `stop_reason`,
   `next_boundary` and `preview_digest`. Approval is for the exact
   request and plan, not a license for other actions. Submit the same plan,
   revision and request ID with `dm_confirmed:true` and digest (omit the
   preview flag or set it false). The complete valid prefix and checkpoint
   commit together. The resulting revision is the event-journal cursor.
   If the first step is blocked, only the reviewed checkpoint is recorded.
4. At the player decision, use `read_mystaria_events` and the existing
   `mystaria_handoff` operation to preview and confirm a consolidated
   private local handoff. Do not advance a PC or resolve an undeclared
   reaction. Campaign publication is a separate reviewed workflow.
5. After a real pause, DM adjudication or other board change, read the
   current state. Resume the exact stored `plan_id` **without** `steps`,
   with a fresh request UUID, current revision, and a fresh preview/approval.
   No silent carry-over of approval across player decisions or stale state.
   A completed plan is not resumable. To intentionally replace a paused
   plan, use a new UUID, new steps and `replace_plan_id` matching the
   old paused plan; preview and obtain approval.

For example, after a reviewed first attack, the next NPC may pass if the
first attack hit, or perform a separately specified attack otherwise:

```json
{
  "actor_token_id": "guard2",
  "round": 3,
  "alternatives": [
    {
      "when": [
        {"kind":"attack_hit","token_id":"guard1","round":3,
         "action_id":"strike","target_token_id":"hero","value":true}
      ],
      "operations": [],
      "advance": true,
      "reaction_review": "DM reviewed pass on an actual hit; no pending reaction"
    },
    {
      "when": [],
      "operations": [],
      "advance": true,
      "reaction_review": "Explicit final pass fallback; DM reviewed reactions"
    }
  ]
}
```

The example uses two passes deliberately; replace the fallback's operations
with the exact intended reviewed action, real supplied rolls and actual
targeting if a different action is desired. An empty `when` is allowed only
on the final alternative. No implicit default or retry if a selected branch
fails. Up to eight steps, three alternatives each, four predicates per
alternative, 32 KiB of plan JSON, and 40 compiled mechanical operations per
commit (plus one internal checkpoint).

## Predicates and stop conditions

| Kind | Fields | Meaning |
|---|---|---|
| `token_present` | token_id, value (boolean) | Exact token exists or does not exist on current board. |
| `out_of_combat` | token_id, value (boolean) | Actual existing token's out-of-combat flag. Absence of flag is false, missing token is unknown. |
| `health_at_least` | token_id, value (nonnegative integer) | Compare actual ordinary Health to explicit threshold. No inference of defeat, Shimmer or other resource. Missing Health is unknown. |
| `attack_hit` | token_id, round, action_id, target_token_id, value (boolean) | Exact retained resolved direct-attack receipt's actual hit result; missing or pending ruling is unknown. |

Predicate conjunctions are three-valued: an explicitly false condition
rules out that branch; otherwise missing evidence stops the sequence
before considering lower-priority alternatives. No arbitrary scripts,
arithmetic, inferred combat outcomes or inferred PC decisions.

The next step is eligible only if initiative/round matches an explicitly
non-player, eligible actor; the original action ledger asserts the active
open turn and hold/reaction state. Each possible branch is structurally
checked with the original NPC compiler. Each selected step is tested with
**commit** semantics in a disposable in-memory engine over the complete
candidate prefix. Preview-only unresolved damage/maneuver results cannot
slip into a committed prefix. A failed step is never partially applied;
a selected invalid branch is not a reason to try another alternative.
The previous valid prefix is presented for review. A non-advancing step
always stops, including an explicit hold or prepared reaction.

## Persistence and safety

The optional `mystaria_npc_plan` state field is validated only in
Mystaria encounters supporting the NPC sequence capability. It stores the
whole plan, plan SHA-256, exact selection history, next step, status,
last committed revision and actual boundary. Older saves need no rewrite;
PF1e rejects the field and the tool. Normal JSON saves and backups
retain the checkpoint; undo/redo restores it along with the corresponding
mechanics under a fresh revision. One latest plan is retained, with
history in the bounded mechanical journal. The private DM state exposes
the saved plan; ordered journal changes expose the compact checkpoint.
It is not added to the tactical recovery PNG data.

The approval digest binds the encounter, exact revision/request, entire
new plan or stored plan digest, selected prefix and checkpoint. The
request receipt includes the same review and is stored atomically with
the mechanics. Exact retries return the original applied revision and
retained result, not a re-execution, even after a later board change.
Changed payloads or stale fresh requests fail. The journal has explicit
retention/size gaps; if detail is no longer retained, do not guess or
reissue an old UUID with a different payload. A generic DM edit or local
command cannot forge the internal checkpoint operation.

## Verification and remaining scope

Synthetic fixtures cover hit/miss/unknown and Health conditions; no match;
stale approval; unselected branch tampering; invalid later step, atomic
partial prefix, unresolved damage, explicit replacement; save/reopen,
resume, undo/redo, exact retry; idle board, hold, PC boundary, checkpoint
forgery, PF1e, auth and encounter isolation; local mechanical journal and
confirmed handoff. Existing deterministic and manual workflows retain
their regression coverage.

This is a deterministic conditional prefix executor, not a stochastic
battle planner. Dice are still supplied/adjudicated; a meaningful new
reaction, missing evidence or changed board requires review. The current
plan is local, not a cross-encounter scheduler or indefinite archive.
Native Windows install, live Slate tool registration and mapped campaign
handoff publication remain separate release work. No canon, live save,
campaign sheet, or existing player-export filtering has been changed.
