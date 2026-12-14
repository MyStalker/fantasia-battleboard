# Mystaria status buildup

Select a character token and open **Statuses**. Record a qualifying delivered
status contact using a stable track ID, display name, source, and DM ruling.
Choose **Add to this track** to reuse its identity. Applications from different
sources accumulate on the same confirmed track. Use separate IDs when the
effect's actual rules require distinct tracks.

## Thresholds and delivered buildup

The ordinary thresholds are one and two times effective status Health. Use
current ordinary Health. The floor for a qualifying Hero is one quarter of
maximum ordinary Health. Shimmer does not enter the calculation. Supply
explicit DM thresholds if Health or Hero eligibility is unknown, at the
unresolved zero-effective-Health boundary, or when a specific combined attack
requires a ruling on Health timing. Fractions are preserved.

Enter delivered points after qualified defenses and exceptions. The default
Power calculator is available for an ordinary damaging status (×1) or pure
status (×3). Halve status Power first for a qualifying advanced-incapacitating
effect and double eligible buildup on a confirmed critical. The operator
supplies the lawful Power, delivery and confirmation.

The tracker records a delivered outcome. Resolve the actual attack,
environmental exposure or intervention through its own procedure before
recording buildup. A hostile action uses its appropriate offensive commitment.
The DM can apply reviewed Health and status updates together in a revisioned
batch, choosing the approved ordering for the specific effect.

Use the **DM-managed exception** mode for different thresholds and clocks.
Toxicity, Hex, Lightning and Charm require it. Their own triggers, resets,
damage, resources and timing remain table adjudications in this slice. Default
mode applies only when the ordinary framework fits the selected effect.

## Clocks and active status

Each new qualifying default contact refreshes the buildup review round to
the current round plus three. This is a review cue. When it comes due, confirm
whether to clear that pool or update the clock before recording new buildup.
An exact turn-of-expiry ruling belongs to the DM. If combat ends or its round
counter goes backward, finite clocks are marked for review. Reviewing the
clocks or clearing them restores the normal workflow.

The active condition has an independent optional review round. A new
qualifying application can activate or escalate severity. A later Health
change alone leaves the tier unchanged. The DM can clear buildup while
retaining an active effect, end the effect while retaining buildup, or remove
the entire track. The [named effects](NAMED_STATUS_EFFECTS.md) authorize limited Burning,
Freeze and Binding turn behavior. The DM confirms clock expiry.

A lawful reduction checks the current applicable thresholds and can immediately
downgrade the active effect. Where the ordinary ally counter is actually
eligible, it removes half effective status Health against a standard effect
or a quarter against an advanced effect. Use the explicit points and removal
controls for named counterplay. A reduction never promotes a tier.

Active standard and advanced statuses appear as DM token badges with separate
notes in the inspector. The per-track player flag and the token's existing
condition visibility must both permit the active badge to appear in the
visual player view. Sources, points, thresholds, clocks and event notes remain
in DM state. Full encounters and bundles preserve the tracks. Reusable token
presets omit live buildup. Tactical PNG recovery omits the new tracks and logs. PR #50 covers the existing PNG metadata policy.

## Authenticated edits

- `apply_mystaria_status` takes exact `token_id`, `status_id`, `name`,
  `source`, `application`, `thresholds`, `visibility`, and `reason`.
  Use `application:{amount}` for delivered points, or
  `{power,delivery,incapacitating,critical}` for the default calculation.
  `thresholds:null` uses the default. `{standard,advanced}` selects a
  DM-managed track. Optional `effect`, `active_due_round` and
  `custom_buildup_due_round` record the adjudicated effect and clocks.
- `edit_mystaria_status` takes exact `token_id`, `status_id`, `kind` and
  `reason`. Kinds are `reduce` (with `amount`), `ally_counter`,
  `clear_buildup`, `end_effect`, `set_clocks` (with one or both
  `buildup_due_round` and `active_due_round`, null clears),
  `set_visibility` (with `visibility`) and `remove`.

Use authenticated edit_encounter preview and review `changes.status_events`.
The exact revision, request ID, digest and explicit DM approval bind changes
and retries. Full DM state includes the last 128 status events, and undo restores
the prior track and event log.

Current rules sources are the Codex at
`bd5f666a7c9f2ded604dd5310fb0b9a823e50d46` (C8).

- `35_Magical_Media_and_Contests.md`, November 22 “Unified status engine”
  rules for default thresholds, Power, application, counterplay, and separate
  clocks. Its named exceptions and open rounding and sequencing still apply.
- `public/players/conditions.md`, “Buildup and severity,” current training
  guidance and named status effects.
- `42_Chyrin_Lovecraft_and_Alchemy.md`, December 1 Toxicity exception.
