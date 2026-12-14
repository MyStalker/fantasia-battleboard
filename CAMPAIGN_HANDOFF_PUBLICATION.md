# Stage 6d-a — campaign-scoped mechanical archive and publication package

## Campaign identity and privacy

Verified December 14, 2026:
- `MyStalker/mystaria-codex` main `bd5f666a7c9f2ded604dd5310fb0b9a823e50d46`,
  [campaigns/slate/README.md](https://github.com/MyStalker/mystaria-codex/blob/bd5f666a7c9f2ded604dd5310fb0b9a823e50d46/campaigns/slate/README.md):
  Stalker is DM, Slate plays Lillia. Confirmed mechanical history belongs to
  that continuity, not shared canon or the distinct
  [campaigns/slate_dm](https://github.com/MyStalker/mystaria-codex/blob/bd5f666a7c9f2ded604dd5310fb0b9a823e50d46/campaigns/slate_dm/README.md)
  Rackette campaign in which Slate is DM.
- `MyStalker/fantasia-campaign` main `cde2957fc4b329fc645dbd6ffd1cf40c0aedf781`,
  [BATTLEBOARD_PROTOCOL.md](https://github.com/MyStalker/fantasia-campaign/blob/cde2957fc4b329fc645dbd6ffd1cf40c0aedf781/BATTLEBOARD_PROTOCOL.md):
  Portia's separate confirmed/drafted/pending handoff workflow remains unchanged.

GitHub repository metadata identified **both campaign repositories as public**.
A full confirmed mechanical document can include private stats, decisions,
conditional branches, hidden creatures, effects and exact event history. Do
not publish it into those public repositories, public rules, chronicles,
character sheets or a player-facing post. The author's earlier deferral of
player-PNG filtering does not authorize publishing a separate raw mechanical
archive publicly.

Instead this slice implements an explicit opt-in, encounter-bound route to a
**dedicated private Slate/Lillia repository selected by the owner**, named
`MyStalker/mystaria-slate-*` (for example the proposed
`MyStalker/mystaria-slate-handoffs`). This is a proposed destination name,
not evidence that such a repository already exists or has been approved.
The exact chosen destination and private visibility must be checked through
the authorized GitHub connector before any real publication. No public
Codex or Fantasia destination is accepted. Do not use an unrelated private
repository or Rackette's continuity. No campaign documents or canon were
modified by development.

## Durable local archive

A confirmed local handoff is still saved at
`<encounter>.json.handoff.json`. Before replacing this latest pointer with
the next confirmed handoff, preserve the previous record immutably at
`<encounter>.json.handoff-history/<handoff-id>.json`. Both archives and
current pointer are verified by document digest, encounter and ID. The
previous record is written and verified **before** advancing the latest
pointer under the save lock; a failed archive write leaves the prior
confirmed checkpoint intact. Interrupted/retried confirmation compares
rather than rewrites an existing archived record. Exact retries can return
an earlier archived confirmation after a later handoff is saved.

Only confirmed handoff documents are archived. Preview/rejected events are
not persisted as confirmed; pre-existing lost or expired events are not
reconstructed. Each complete covered range retains the ordered mechanical
journal as it stood at the confirmation, including compensating revisions.
Follow the previous handoff ID backwards; if a pre-upgrade handoff or
unrecorded history is unavailable, report the gap. The latest file plus
archive directory are long-term local retention, not an unbounded in-save
journal; disk capacity and backups remain the operator's responsibility.
Back up these sidecars together with the encounter JSON, its backup,
and other local assets. Do not add the private archive to tactical/player
PNG recovery or to source control.

## Opt in to the bridge

A local startup configuration (not remote arguments) binds all four:
campaign `slate`, exact existing Mystaria encounter UUID, dedicated private
repository name and fixed destination directory. An explicit bridge opt-in
is required on each run. The binding persists separately from encounter
mechanics as `<encounter>.json.publication-binding.json`. It cannot be
silently remapped, and is checked against the exact disk save at startup.
An existing binding does not enable publication without flags. A wrong
campaign, mismatched UUID, PF1e board, arbitrary public/wrong repository or
missing opt-in fails closed. The new route is unavailable to Portia and
to an unbound Mystaria bridge.

Example add these arguments to the **correct Slate bridge's editor startup**
only after the owner chose an actual private dedicated repository:
```
--publication-campaign slate --publication-encounter <exact-encounter-UUID> --publication-repository MyStalker/mystaria-slate-handoffs
```
The existing local bridge key and explicit encounter-specific MCP startup
are still required. No GitHub credential is copied to the local editor;
no network connection, database or extra service is introduced.

## Publication protocol — authorized GitHub connector

1. Finish the mechanical sequence and confirm `mystaria_handoff` at the
   reviewed player decision/hold/end boundary. The exact local handoff
   ID survives subsequent board changes.
2. Call `mystaria_handoff_publication` with optional `handoff_id` (defaults
   to latest confirmed record). Inspect its compact manifest. With
   `include_content:true`, it also supplies exact UTF-8 Markdown with the
   original machine-readable verified document. Oversized (above 128 KiB)
   documents return `manual_transfer_required`, never truncated content.
3. The manifest fixes repository, required visibility **private**, branch
   `main`, and a create-only path:
   ```
   campaigns/slate/encounters/battleboard/<encounter-UUID>/<handoff-ID>.md
   ```
   It includes previous ID, exclusive/inclusive revision cursors, document
   digest, exact Git blob SHA, byte length and deterministic publication ID.
   The mechanical record is not a confirmed narrative or a shared canon
   change. Do not modify the public Live Chronicle from this archive.
4. Obtain explicit DM approval for publication to the exact private
   destination (not merely approval to resolve mechanical actions).
   Check current repository metadata with the GitHub connector
   (`list_repositories`: exact repository_full_name, visibility private,
   intended owner and permissions). If missing, public, internal, not
   verifiable or not authorized, stop and leave the record local.
   Use `compare_commits` with `base:main,head:main` to resolve a precise
   current branch SHA if needed; its identical base commit is the
   snapshot to read. Fetch the exact path first. If the file already exists
   and its blob SHA matches, do not write again; verify the existing
   version at a specific commit. If it differs, stop for DM reconciliation;
   never use update_file, overwrite, delete, or append another duplicate.
   Treat a fetch/access failure as uncertain, not proof of absence.
5. If confirmed absent, call GitHub `create_file` with manifest repository,
   branch, path and **unchanged** content. Include the handoff ID in the
   commit message. Fetch the file at the returned commit and verify its
   exact blob SHA and its continued presence on the intended private main.
   Recheck repository visibility. On timeout/conflict, resolve latest
   branch commit, fetch at it and compare before retrying. No new request
   or duplicate file just because a response was lost.
6. Only after actual successful connector verification, call
   `record_mystaria_handoff_publication` with handoff_id, publication_id,
   verified_blob_sha, exact verified_commit (the commit at which the
   connector verified the file), verified_repository_visibility:"private",
   and dm_confirmed:true. This records a **client-reported read-back** in
   the guarded local archive; the bridge independently verifies the package
   hash and receipt persistence, but cannot verify GitHub network state.
   Repeated matching read-back uses the original receipt.
   Incorrect SHA, identity, visibility, destination or scope rejects.

A failed publication or missing receipt never advances initiative,
changes character data, or loses the confirmed archive. The next handoff
may still be confirmed locally; previous unpublished records remain
addressable by ID. Do not use a fake verified commit in live play.

## Manual oversized or offline export

For an explicitly bound local board, export the exact Markdown and manifest
without starting a bridge:
```powershell
py -3.10 -m battleboard.campaign_publication --file local-data/slate-encounter.json --encounter <UUID> --handoff-id <handoff-ID>
```
This creates and verifies one local
`<encounter>.json.handoff-history/<handoff-ID>.publication.md` file.
It never overwrites differing content. Transfer only to the approved
verified private destination and verify SHA as above. No GitHub write is
performed by the command.

## Windows / hosted synthetic smoke

The supported source bridge advertises the new tools, but the separately
hosted Mystaria Local Test portal has to be updated/restarted and refresh
tool registration by the operator. Its deployed gateway/configuration was
not available in the Battleboard repository. Do not assume it is updated
because source main changed.

Create a dedicated throwaway encounter, not a live save. Example PowerShell
from updated repo (use fresh filenames; optional test-only binding points to
a hypothetical private destination and must **never** be published):
```powershell
$smoke = py -3.10 -m battleboard.smoke_fixture --file local-data/slate-stage6d-smoke.json | ConvertFrom-Json
$smoke
py -3.10 -m battleboard.editor --file $smoke.file --port 18976 --bridge-port 18977 --bridge-key-file local-data/slate-stage6d-smoke.bridge-key --publication-campaign slate --publication-encounter $smoke.encounter_id --publication-repository MyStalker/mystaria-slate-smoke-test --open
```

Use a separate dedicated smoke MCP/tunnel binding with the same key file,
port 18977 and the printed encounter UUID:
```
py -3.10 -u -m battleboard.remote_mcp --port 18977 --key-file local-data/slate-stage6d-smoke.bridge-key --encounter <printed-UUID>
```
In the existing portal use the Slate namespace, not Portia; check which board
is attached before any mutation. If the existing portal is bound to a live
campaign, read-only discovery only until the synthetic binding is confirmed.
Do not change its Portia configuration. Before smoke writes, read board
and DM state and verify exact printed UUID and the three SYNTHETIC token
names. Preview a sequence of the two NPC passes/attack operations to the
player boundary, obtain DM approval, and execute once; verify exact retry,
journal page, local handoff and publication manifest with the expected
**test-only** destination. No synthetic records may be committed to a real
campaign repository. No fake GitHub publication acknowledgement in the
hosted smoke. Verify actual real publication separately after private repo
selection and explicit DM authorization; then restore original portal
binding. Windows offline/editor UI checks remain separate.

## Acceptance and limitations

Synthetic tests cover create-only exact content/digest, archive preservation
before next confirmation and on failure/retry/reopen, earlier handoff
confirmation retries, wrong campaign/repo/encounter/PF rejection, absent
opt-in, archive/binding tampering, public visibility rejection, local manual
export, exact reported receipt retry, no board mutation, no overwrite and
disposable fixture creation. Authenticated loopback exercises conditional
NPC plan through local handoff and simulated connector read-back without
writing any real campaign repository. This is **not** actual deployed
tunnel validation or real GitHub handoff publication. No approved private
destination is assumed; until one is selected and verified, retain full
records locally. Long-term local archive stores confirmed handoffs forward,
not every pre-existing journal event forever.
