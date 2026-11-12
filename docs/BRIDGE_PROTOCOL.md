# ChatGPT Bridge Protocol

**Status:** The opt-in local move bridge is implemented and verified from ChatGPT Work through its local client. A remote custom MCP connection is still pending.

## Use the local move bridge

From the Battleboard repository folder, start a synthetic encounter in PowerShell.

```powershell
py -3.10 -m battleboard.editor --demo --file local-data/bridge-demo.json --port 8766 --bridge-key-file local-data/move.bridge-key --open
```

This starts the DM editor on port 8766 and the move listener on port 8767. The editor creates the key file if needed. Keep it in the local ignored directory. The bridge stays off when the editor starts without `--bridge-key-file`. The same launch flags can be used with another encounter file.

In ChatGPT Work on the same computer, ask to move Scout two squares east. Work reads the board and queues the move through the local client. Open **Bridge moves** in the DM editor, review the token and coordinates, and choose **Approve move** or **Reject move**. Refresh the proposal list if you opened it before a request arrived.

### Local client

```powershell
$board = py -3.10 -m battleboard.bridge_client read | ConvertFrom-Json
$proposal = py -3.10 -m battleboard.bridge_client propose --encounter $board.encounter_id --revision $board.revision --token scout --x 7.5 --y 6.5 | ConvertFrom-Json
py -3.10 -m battleboard.bridge_client status $proposal.request_id
```

Use the encounter UUID, revision, and token ID returned by `read`. Coordinates are absolute token-center positions in squares. The client defaults to port 8767 and `local-data/move.bridge-key`. Pass `--port` or `--key-file` before the subcommand to match another launch.

### Local boundary

- The bridge listens on 127.0.0.1 and accepts only authenticated reads, single horizontal move proposals, and status checks. Reads include arena dimensions, token IDs, names, positions, altitudes, and footprints. The DM editor has a separate listener for approval and rejection.
- A proposal uses the current encounter and revision. A committed edit makes outstanding proposals stale. Unreviewed moves expire after 10 minutes and pending proposals end when the editor stops.
- Retrying the same proposal with the same request UUID returns its receipt while retained. Reusing an ID with a different payload is rejected. Applied receipts can also be recovered from the bounded save history after restart.
- Approval applies one validated move as an undoable edit. It preserves the token's altitude. A local client needs no editor session credential to queue or check a proposal.
- This listener is for the trusted local desktop. Keep the DM listener local and separate from any future connector. A remote connection requires its own integration and verification.

## Future connected capabilities

### Trust boundaries
ChatGPT is an untrusted command proposer, not an authoritative Pathfinder referee. The DM remains in control. Local backend is the only state writer. Manual UI and bridge operations pass through identical validation. External network access is disabled by default: localhost binding and explicit, authenticated opt-in only.

### Model
Each encounter has a UUID, schema_version and monotonically increasing revision. Each token has an immutable ID. Operations reference IDs, never display-name guesses. Commands include expected_revision; conflicting/stale edits are rejected instead of silently overwriting local changes. All applied changes are audit logged and reversible.

### Envelope
```json
{
  "request_id": "unique-id",
  "encounter_id": "encounter-id",
  "expected_revision": 12,
  "operations": [
    {
      "type": "move_token",
      "token_id": "sky",
      "position": {"x": 8, "y": 5, "z_ft": 20}
    }
  ],
  "preview_only": true
}
```

### Proposed capability groups
Read: get_state, list_tokens, get_public_projection.
Preview: validate_batch, preview_changes.
Write: move_token, move_tokens_batch, set_token_properties, add_token, update_annotation, apply_changes, undo.
Export: preview_player_png, export_player_png.

Use allow-listed operations, field-level authorization, schema checks, bounds/finite-number validation, maximum batch size, strict request ID deduplication, and an audit log. Player damage/healing and rule resolution require confirmed DM input; never infer dice results.

### Authorization and security
Require authenticated transport to a restricted endpoint. Protect credentials via OS user-level secret storage or ignored local environment file. Never store tokens in repository, URLs, exported PNG, or application logs. Keep filesystem reads restricted to approved encounter asset directories. Use explicit user approval for privileged changes. Limit request size and defend against arbitrary path traversal.

An external ChatGPT connector/tunnel requires separate security review and end-to-end verification. Existing Mystaria gateway does not establish Battleboard access.

### Acceptance tests
- Reject unknown token IDs, invalid coordinates, stale revisions, prohibited field changes, nonfinite numbers, and oversized batches.
- Atomic batch failure leaves state unchanged.
- Preview is non-mutating and returns proposed diff.
- Successful writes update revision and undo history.
- Unauthorized caller cannot read DM state or write.
- Reconnecting after lost response cannot double-apply a request ID.
- Remote smoke test is required before claiming ChatGPT can directly move a token.
