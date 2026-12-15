# Stage 6b — private event journal and local handoff

## Commit coverage and persistence

A Mystaria full encounter save now retains a separate private mechanical
journal, appended atomically with each committed revision. New entries
contain the exact ordered applied operation arguments, consolidated mechanical
before/after changes and calculation receipts, plus request/digest where
applicable. The revision is the event cursor; operation array order is
preserved within its commit (including each NPC step and initiative boundary).
No previews, rejected batches or duplicate retries create journal entries.
Undo/redo append compensating revisions with the restored revision and
reviewed changes; they do not erase confirmed entries.

Old saves open unchanged. Journal coverage starts at the first newly
committed revision; the first entry records the preceding revision. The
current retention window is 512 commits / approximately 8 MiB serialized,
with a 512 KiB per-entry cap. Oversized individual payloads are marked
incomplete rather than blocking ordinary manual board operation.
Backup recovery records a possible lost revision explicitly. Older saves
without captured history, expired entries and recovery gaps never appear
as complete coverage. Journal is saved only in the full DM session, not
the player projection, recovery PNG or independent portable encounter
snapshot. Older executables that do not recognize this additive session
field cannot open newer journal-bearing saves; preserve usual backups.
PF1e session format and behavior are unchanged.

Within retained coverage, bridge request lookup extends past the original
100-entry history. Exact retry returns the applied revision and retained
consolidated change receipt; it does not roll or apply again. Neither
journal nor existing roll log is an unbounded external archive.

## Local DM editor (Stage 7c-a)

See [MECHANICAL_HISTORY_EDITOR.md](MECHANICAL_HISTORY_EDITOR.md) for the
new **DM log / Log & handoff** panel. It reads exact revision-paged
mechanics with explicit gaps, expandable receipts, verified local
checkpoint and boundary, digest-bound preview/confirmation, confirmed
archive read, private compact-report copy and full JSON download.
New handoffs also retain current server-derived movement/exception
status summaries, raw exception tracks and the compact plan checkpoint,
without rewriting existing confirmed records. No external publication
or board advance from confirmation. The following authenticated remote
MCP protocol is unchanged.

## Read the journal

Authenticated `read_mystaria_events`:

```json
{"expected_revision":42,"after_revision":37,"limit":10}
```

An encounter is bound by the existing bridge configuration. Starting cursor
is exclusive; ending revision is inclusive. Follow `next_after_revision`
with the **same** expected board revision while `has_more` is true.
`complete`, `earliest_cursor` and `gaps` indicate page coverage. Keep the
original requested cursor and inspect every page; an incomplete page must
be manually reconciled. An initial cursor at a known existing revision must
represent a DM-verified baseline, not a guess about prior event coverage.

## Consolidated local handoff

At an actual player decision, recorded reaction/decision hold, or ended
encounter, call authenticated `mystaria_handoff`:

```json
{"expected_revision":42,"after_revision":37,"preview_only":true}
```

The preview contains an encounter/ruleset-bound handoff ID, exclusive start
and inclusive end revisions, prior confirmed handoff ID where available,
ordered covered journal entries, active initiative/actions and relevant
current token positions, conditions and resources. Complete coverage is
required; if gaps are present the tool returns incomplete with no approval
digest. Excessive coverage must be reconciled through paged reads manually.

After DM approval, submit the identical cursors with `preview_only:false`,
`dm_confirmed:true` and returned `preview_digest`. This persists and verifies
one private local `<encounter>.json.handoff.json` sidecar. A retry of the
current confirmed handoff with the same digest returns its ID and ending
revision; a different digest rejects. The next handoff must begin at the
last confirmed ending revision, chaining its ID. The save lock and disk
state are verified before writing, and the sidecar's hash is verified after
write. Handoff confirmation does not advance board revision or initiative.
The local file intentionally contains private mechanical information; it is
not a player-facing export.

Stage 6d-a preserves each replaced confirmed handoff in a separate local
immutable archive and provides a campaign-bound create-only package and
client-reported GitHub verification receipt. See
[CAMPAIGN_HANDOFF_PUBLICATION.md](CAMPAIGN_HANDOFF_PUBLICATION.md).
The local bridge never writes GitHub itself. Actual publication requires
the DM's approved private Slate destination (existing repos are public)
and the authorized connector's read-back. Do not write Slate events into
Portia's Fantasia handoff or the public Codex. A recovered/older unrecorded timeline requires explicit DM
reconciliation, not fabricated events. Full stochastic sequence branching
and indefinite event retention remain follow-up work.

Acceptance: synthetic committed/preview distinction, in-order operations,
undo/redo compensation, reload, recovery and retention gaps, extended
idempotency, authenticated read/confirm, stale/cross-encounter/PF rejection,
local handoff digest verification and confirmed-cursor continuity.

Verification: 173 Python and 46 Node tests pass, including authenticated handoff confirmation and recovery/undo/redo coverage.
