# Stage 7c-a — private mechanical log and local handoff UI

The Mystaria editor now exposes **DM log** in the workspace toolbar and
**Log / handoff** in the inspector. It uses the existing authenticated
local editor, ordered revision journal, handoff builder and atomic archive.
No new ruleset calculations, command types, database, persistent encounter
schema, or external network writes. Pathfinder's existing dice, history,
combat recap and manual operation are unchanged; the native Mystaria
journal panel is not enabled in PF1e.

## Review a combat sequence

- Open DM log. It stays on the compact combatant dock and works with
  existing map focus and independent initiative. Recent revisions are
  loaded automatically when the log is visible. The first view starts
  after revision max(0, current revision - 10); it is explicitly a range,
  **not** a claim of complete encounter coverage.
- Enter an exclusive revision cursor, use **Recent revisions / From
  beginning**, or navigate **Previous / Next page**. Requests are
  bound to the exact encounter and current revision; the server uses
  existing bounded journal pages (10 entries requested by the UI,
  possibly fewer due to the journal byte limit). Inspect the returned
  earliest retained cursor, page start/end, completion and explicit
  gaps. A recovered or expired entry is not treated as known history.
- Each revision card contains compact, grouped mechanical summaries:
  initiative before/after, direct attack d20, recorded total/defense,
  hit/critical and **calculated** damage and route; actual recorded
  per-hit Health/Shimmer/Guard changes, resource pool changes and
  Shimmer Break detail; maneuver outcome, position/condition changes,
  action events, status buildup/severity and clocks where available,
  movement availability and NPC plan checkpoints.
  Actual pool values are not derived from a calculated damage number.
  IDs refer to the stored historical receipt, not inferred current
  character names. Undo/redo is marked as a compensating revision,
  not deleted/replayed history. Preview-only and failed actions
  do not appear in the journal.
- Individual cards show a bounded summary with an explicit overflow
  indication. Expand **Exact private receipt** for all operation
  arguments in order and the complete stored mechanical changes.
  Within a revision the readable summary groups changes by kind;
  the authoritative sequence and calculations remain in its exact
  recorded operation/event arrays. The UI does not claim to infer
  a complete new dice transcript from a net resource delta.

## Confirm a consolidated handoff

Open **Consolidated local handoff** in the same panel.

1. The status block reads the verified local latest handoff ID and
   ending revision, the earliest journal cursor, and the existing
   eligible decision boundary. No distinction between combat-ready
   and ended is invented when the board has no active round.
   An ordinary NPC turn is not eligible; a player decision, recorded
   hold or no active round uses the existing handoff eligibility rule.
2. The existing last confirmed ending revision is the mandatory
   exclusive starting cursor and is not editable. With no confirmed
   handoff, the initial cursor defaults to 0. Only if the DM has
   verified the earlier mechanical history independently may a
   nonzero initial cursor be explicitly entered and checked as
   reviewed. The local editor rejects a nonzero initial baseline
   without that review. It never auto-selects an expired/unknown
   starting range. If a recovered board is behind the previous
   confirmed cursor, stop for reconciliation.
3. **Preview consolidated handoff** checks the complete selected range
   through the current board revision. Any recorded gap yields
   incomplete coverage and **no confirmation digest**.
   The DM sees a private compact report and may expand the exact
   proposed document. The compact report groups stored results but
   does not replace the authoritative full document. Newly built
   handoffs also retain the existing server-computed current movement,
   status-exception summaries, exact current status-exception tracks
   and a compact NPC-plan checkpoint (if present), alongside the
   original resource/condition/action snapshot. No old confirmed
   document is rewritten, and no new mechanics are calculated by
   the browser.
4. **Confirm exact local handoff** is enabled only for the exact
   reviewed preview digest, encounter, starting cursor and revision.
   Form edits, changed state or refresh invalidate the preview;
   late asynchronous responses cannot re-enable stale approval.
   Confirmation writes only the existing local sidecar and immutable
   prior-handoff archive. It does not mutate combat, resources,
   initiative, conditions, action state, board revision, persistent
   character records or GitHub. If a response is lost, retry the
   identical digest or refresh the confirmed checkpoint. No new
   handoff ID is allocated for an identical retry.
5. After confirmed save, retrieve the verified full record. In the
   confirmed-record section an empty ID reads the latest record;
   supply an exact previous handoff ID to retrieve its immutable
   archive. Invalid/archive-missing IDs fail, not substituted with
   the latest handoff. **Copy compact DM report** creates a private
   text/Markdown-style summary of all covered revisions and final
   relevant combatant/resource state. **Download verified JSON**
   provides the full verified record object, including its original
   document digest (pretty-printed JSON transport, not a promise of
   byte-identical local file encoding). Both controls require an
   actual confirmed read, never a preview. Changing the requested
   record ID invalidates previously loaded export/copy controls.

This is **DM-only** content, never a sanitized player report or a
public campaign-canon post. No copy or download automatically
publishes anything. The earlier private publication workflow remains
a separate explicitly bound connector operation; existing campaign
repositories are not appropriate destinations for raw private logs.
No source records or player export filtering have been changed.

## Local API

All four endpoint requests are JSON POSTs and require the existing
editor session key and exact local Origin. They require encounter
ID and expected revision, use the selected editor's actual save
path (including separately opened recovered/new-encounter tabs),
and fail closed in Pathfinder or the wrong encounter.

| Endpoint | Arguments besides encounter_id / expected_revision | Result |
|---|---|---|
| `/api/mechanical-events` | after_revision, limit? | Existing exact journal page, coverage and gaps. |
| `/api/handoff-status` | None | Verified last local handoff summary, eligible boundary and earliest retained cursor. |
| `/api/mechanical-handoff` | after_revision, preview_only?, dm_confirmed?, preview_digest?, baseline_reviewed? | Existing handoff preview, incomplete result or exact local confirmation. Initial nonzero cursor requires baseline_reviewed:true. |
| `/api/handoff-record` | handoff_id? | Current or exact archived verified record and response scope. |

The status/record readers verify that the on-disk save matches the
memory snapshot under the existing save lock. Confirmation delegates
to the existing atomic handoff implementation. No arbitrary filesystem
path is accepted; immutable archive lookup validates the exact digest
ID and local encounter identity. Existing authenticated remote tools
and conditional sequence behavior are unchanged.

## Verification

271 Python and 75 Node tests (346 total). Synthetic local HTTP checks
cover both authentication headers, scope and ruleset checks, stale
revision, paging and gaps, NPC/player boundaries, explicit initial
baseline review, preview digest validation, local confirmation without
board mutation, retries, archive retrieval, recovered tab file isolation
and old unrecorded history. Browser-side formatter/state tests check
recorded calculations versus actual pool changes, incomplete coverage,
late responses, wrong revision/digest, baseline review, and confirmed-only
copy/download. Editor JavaScript syntax and 391 unique DOM IDs checked;
all 365 prior IDs retained. No live encounter or campaign writes, no
new GitHub publication, no claim of rendered Windows or deployed MCP smoke.
The local browser binary limitation from Stage 7b-b remains outstanding.

Next: performance/usability verification on larger synthetic encounters,
complete Windows offline and hosted Slate smoke, private archive destination
approval/verification, and a direct approved current-d20 sheet adapter when
that source format exists. Broader unresolved Mystaria rule choices remain
manual under the existing approved canon mapping.
