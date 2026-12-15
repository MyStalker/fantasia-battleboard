# Proposed Mystaria MCP and DM sequence protocol

Existing authenticated bridge bound to an encounter and namespace remains.

Stage 2a: for tagged Mystaria boards, `measure_range` now returns
`measurement: geometric_only`, horizontal center/base 3D distances, signed
elevation, horizontal footprint gap, optional body gap and overlap. Unknown
height means null volume geometry; legal reach and movement cost are always
null until sourced. `read_board` exposes tagged capabilities and actual height
and support (where known). `read_dm_state` includes full terrain properties.
Existing PF response shape unchanged. This source is not deployed to the
Windows adapter yet.

Stage 2b adds authenticated movement ledger operations via existing edit_encounter; see [MOVEMENT_SYSTEM.md](MOVEMENT_SYSTEM.md) for exact fields, DM approval/preview_digest, current budget summary and limitations. No PF turn resolver used in Mystaria.
Stage 3 adds native resource and effective-stat reads, plus explicit
`set_mystaria_resources`, `set_mystaria_stats`, `adjust_mystaria_resource` and
`record_shimmer_break` in edit_encounter. Preview plus exact digest and DM
approval required; resource event snapshots are not yet an append-only handoff
cursor. Exact shapes and limits in [COMBATANT_RESOURCES.md](COMBATANT_RESOURCES.md).
Stage 4A now supports scoped action proposals/transitions, decision holds, initiative
recording, and in-order native turn advancement through edit_encounter. Read the
current action budget and pending state before preview/approval; use the exact
returned digest and request ID. Do not use the PF run_combat_turn for Mystaria.
See [ACTION_ECONOMY.md](ACTION_ECONOMY.md) for shapes and safeguards.
The first Stage 4B slice adds `resolve_mystaria_direct_attack` to edit_encounter.
Use the actual committed action ID, exact target ID, DM-supplied dice and effective
values. Typed inputs support separate physical and energy components. The DM
supplies post-defense energy and its ruling. Review the calculation and routing
receipt. When `awaiting_ruling` is true,
obtain the DM decision before finalizing. See [DIRECT_ATTACKS.md](DIRECT_ATTACKS.md).
Direct attacks accept optional DM-adjudicated net Pressure and pre-Pressure Reflex.
For a committed control check, `resolve_mystaria_maneuver` returns
`changes.maneuvers` and binds the effect and optional condition to the reviewed
command. See [PRESSURE_AND_MANEUVERS.md](PRESSURE_AND_MANEUVERS.md).
The status tracker accepts `apply_mystaria_status` and `edit_mystaria_status`.
Preview qualified contact, reduction, clocks and the resulting tier before approval.
The complete command shapes are in [STATUS_BUILDUP.md](STATUS_BUILDUP.md).
Named Burning, Freeze and Binding profiles use `set_mystaria_named_effect`.
Advancement preview includes due Burning and any unresolved phase/routing.
See [NAMED_STATUS_EFFECTS.md](NAMED_STATUS_EFFECTS.md).
Stage 5a adds `preview_mystaria_targeting`, a private read-only tool requiring
the exact current revision. See [TACTICAL_TARGETING.md](TACTICAL_TARGETING.md)
for path and area arguments, geometry results and confirmed smoke modifiers.
Stage 5b adds `trigger_mystaria_prepared_defense` and
`resolve_mystaria_prepared_defense` in edit_encounter, with linked holds,
player decision confirmation, and private before/after reaction receipts.
See [PREPARED_DEFENSES.md](PREPARED_DEFENSES.md).
Stage 6a adds `execute_mystaria_npc_sequence` for deterministic approved NPC
prefixes; see [MYSTARIA_NPC_SEQUENCE.md](MYSTARIA_NPC_SEQUENCE.md). The original
fixed prefix remains available unchanged alongside Stage 6c below. Exact revision, request ID, digest,
in-order explicitly non-player actors and planned pause boundaries are checked.
No automated dice, arbitrary fallback or player resource decisions.
Stage 7a adds `import_mystaria_character` via `edit_encounter`.
See [CHARACTER_IMPORT.md](CHARACTER_IMPORT.md). Requires reviewed exact-version
snapshot, source identity, explicit placement and player classification.
Creates an independent local token, never modifies a source character sheet.
Stage 7b-a adds `reconcile_mystaria_character` via `edit_encounter`.
Exact reviewed snapshot + existing token/source identity + explicitly
selected fields; profile, existing reserve maxima/labels and system
capacities only, no current resource or combat state replacement. Preview
the exact revision and approve the returned digest. Private last partial
review records the source revision, selected fields and snapshot SHA-256;
no persistent source write. See [CHARACTER_IMPORT.md](CHARACTER_IMPORT.md).
Stage 6b adds `read_mystaria_events` and `mystaria_handoff` for the
bounded committed-revision journal and reviewed local handoff sidecar.
See [MYSTARIA_EVENT_JOURNAL.md](MYSTARIA_EVENT_JOURNAL.md). This covers retained
local commits, including compensating undo/redo; it does not claim old,
expired or recovered-gap coverage, indefinite archival or automatic
campaign publication.
Stage 6c adds `execute_mystaria_npc_plan` for an explicit conditional plan,
first-match predicates and an encounter-local saved cursor. See
[RESUMABLE_NPC_PLANS.md](RESUMABLE_NPC_PLANS.md). The selected valid prefix
and checkpoint are one revision/undo unit. Missing evidence, invalid step,
hold, PC decision or bounded operation limit stops execution; no implicit
fallback. Preview/digest and explicit approval cover the precise plan
and selected prefix. After a meaningful pause, resume by stored plan ID
with exact current revision and new reviewed request. Supplied actual dice
only; the existing private journal and verified local handoff consume the
same committed results.
Stage 6d-a adds `mystaria_handoff_publication` and
`record_mystaria_handoff_publication` on an explicitly opted-in Slate/Lillia
bridge. See [CAMPAIGN_HANDOFF_PUBLICATION.md](CAMPAIGN_HANDOFF_PUBLICATION.md).
Confirmed local handoffs are archived immutably before pointer replacement.
The exact Markdown package binds campaign, encounter, approved dedicated
private repository, create-only path, blob SHA and publication ID. Both
existing campaign repositories are public; do not publish DM-only logs
there. Authorized GitHub connector checks private visibility and exact
read-back; the local receipt records that client report, not a network
verification. Hosted deployment and real publication remain Stage 6d-b.
Stage 5c adds `put_mystaria_zone` and `remove_mystaria_zone` through
edit_encounter; see [BATTLEFIELD_ZONES.md](BATTLEFIELD_ZONES.md). Private
targeting reports configured zone contacts and the DM-configured deadline
is processed at the normal turn boundary. No inferred spell mechanics.
Stage 5d adds reviewed `paint_mystaria_tiles` through edit_encounter.
See [TERRAIN_PAINT.md](TERRAIN_PAINT.md). Paint/erase an exact named tile layer
with DM-provided properties, never unrelated terrain.
Stage 5e adds `resolve_mystaria_fall`, `record_mystaria_hp_knockout`,
`recover_mystaria_hp_knockout` and `reset_mystaria_knockout_count` through
edit_encounter. See [FALL_AND_RECOVERY.md](FALL_AND_RECOVERY.md).
Preview the resulting recovery receipt, exact digest and DM-confirm; unknown
survival, overflow and hazard cases remain manual.
Stage 5f adds `resolve_mystaria_environmental_impact`, `apply_mystaria_burial`,
`counter_mystaria_burial` and `break_mystaria_burial` through edit_encounter.
See [ENVIRONMENTAL_IMPACTS.md](ENVIRONMENTAL_IMPACTS.md). Actual geometry,
eligibility/cover, restraint and H timing are explicitly DM-reviewed.
One area check per victim and one committed aimed action; automatic routing is
atomic. Burial counters and status Break use guarded existing resources/actions.
MCP source `battleboard/remote_mcp.py` and `dm_commands.py`; live Mystaria Local
Test advertised `portia_*` and `slate_*` tools, including board/DM reads,
range, preview, resolve_attack and run_combat_turn (PF-shaped today). Only
schema inspection; no claim that native Windows integration is deployed.
Preserve all existing Portia behavior, receipts and auth; no shared global active
board or arbitrary path/file operations. Bridge identity must match campaign,
encounter ID, ruleset/version, revision; reject mismatches before mutation.

Read capabilities: compact revision, IDs, resources/unknowns, available actions,
active actor, pending reactions, terrain/volumes, rule version. Read private
inspector only for DM. Range, path, LOS/LOE/AoE preview returns breakdown,
affected IDs, unresolved rulings and current revision. Player PNG through strictly
sanitized projection only. Legacy PF-shaped attack must refuse Mystaria states.
Manual DM outcomes accepted through explicitly typed, revisioned commands.

Longer-term sequence envelope (beyond implemented Stage 6c): preview request with encounter/campaign/ruleset,
base revision, bounded ordered NPC plan (actor IDs, actions, intended targets,
movement path/commitment, allowed branches and stopping predicates), plus
no-RNG checks. Return plan ID/content digest, preview findings and unresolved
choices. DM approves exact proposal incl explicitly specified fallbacks.
Execution references digest, expected revision, distinct UUID per committed turn,
scope and approval record. Recheck per-turn state/targets, actor eligibility,
costs, reactions, triggers, environmental consequences and approved fallback.
Do not skip turn order. Pause at next PC decision, unapproved reaction, plan
invalidation, unresolved ruling or significant change. No PC voluntary
actions/resource choices. No reapproval for routine operations already covered.
Turn transaction atomic, sequence resumable with committed cursor rather than
all-or-nothing across independent turns; exact retry returns prior receipt, stale
or different payload rejected, no reroll, no duplicate damage. Do not claim
approval solely from a caller flag unsupported by trusted DM workflow. Store
receipt + rolls + effects + cursor in same durable mechanical transaction; current
separate roll log and bounded revision history require strengthening.

Append encounter-scoped monotonic mechanical event IDs; include action intent,
actual rolls, rule/source/override, conditions, resource deltas, actor/target,
revisions, visibility. Undo records compensating events and reconciles pending
handoff; never silently erases adjudicated history. Persist handoff at next
player decision, valid encounter/revision and exclusive start/inclusive end
cursor, preceding confirmed handoff ID, outcome and pending rulings. Use stable
handoff ID for retries, publish one consolidated report rather than repeated
turn summaries; filter player-facing secrets. Fantasia campaign protocol at
[campaign main snapshot](https://github.com/MyStalker/fantasia-campaign/blob/cde2957fc4b329fc645dbd6ffd1cf40c0aedf781/BATTLEBOARD_PROTOCOL.md)
retains its existing Pending/Drafted/Confirmed workflow. Mystaria handoff target
requires an explicitly approved dedicated private campaign target and verified publication; do not write Slate events into Fantasia.
Update DM-approved campaign docs only when relevant and authorized.

Acceptance: synthetic dual-namespace auth/isolation, same-revision duplicate and
stale tests, preview no state/roll mutation, sequence pauses at PC reaction and
invalidated fallback, cross-campaign/encounter rejection, crash after roll/commit
retry, stable ordered handoff event coverage, no private metadata in player PNG.
Windows connected smoke on disposable scenarios required before deployment.

### Stage 5g: layered traversal

The private exact-revision `preview_mystaria_targeting` also accepts
`movement:{token_id,path:[{x,y,z_ft}],mode,support?}` (path excludes start).
Use it before approved movement; returns actual/unknown swept volume contacts,
water start/end relationships, configured restrictions, body contacts and nullable
configured planar cost. See [LAYERED_TRAVERSAL.md](LAYERED_TRAVERSAL.md). Actual
movement legality, swim/air/ability restrictions, cover and reactions remain DM
reviewed. Optional `layered_euclidean` table ruling integrates configured surface
cost; explicit DM cost remains available. No new mutation endpoint.

### Stage 5h: fire and ash media

Use exact-revision reviewed `update_mystaria_medium {method,inputs,reason}`
through existing edit_encounter. See [FIRE_AND_ASH.md](FIRE_AND_ASH.md) for
record/convert/cool/age/round_fire/expose/douse/remove/visibility shapes.
Review `changes.medium_events` and status/terrain changes. No automatic
attack, resource consumption or player choice; actual legal effects only.

### Stage 5i: advanced elemental statuses

Use exact-revision reviewed `update_mystaria_advanced_status {token_id,method,inputs,reason}` through existing edit_encounter. See [ADVANCED_STATUS_EFFECTS.md](ADVANCED_STATUS_EFFECTS.md) for its complete shapes, `changes.advanced_statuses`, status/transfer receipts and exact actor-only NPC affected-turn reviews. No automatic energy mitigation, uncertain action-loss timing or player choices. Read the private derived advanced_statuses references.

### Stage 5j: persistent and mental status exceptions

Exact revision and reviewed `update_mystaria_toxicity`, `update_mystaria_hex`,
`update_mystaria_psychic` operations through existing edit_encounter. Complete
input shapes and ruling boundaries: [STATUS_EXCEPTIONS.md](STATUS_EXCEPTIONS.md).
Read derived private status_exceptions; preview status exception receipts and
resource changes, resolve actual damage and timing before advancement.
