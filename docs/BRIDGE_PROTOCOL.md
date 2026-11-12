# ChatGPT Bridge Protocol — Proposed v0.1

**Status:** Architectural contract only. Connection mechanism and API not implemented or verified.

## Trust boundaries
ChatGPT is an untrusted command proposer, not an authoritative Pathfinder referee. The DM remains in control. Local backend is the only state writer. Manual UI and bridge operations pass through identical validation. External network access is disabled by default: localhost binding and explicit, authenticated opt-in only.

## Model
Each encounter has a UUID, schema_version and monotonically increasing revision. Each token has an immutable ID. Operations reference IDs, never display-name guesses. Commands include expected_revision; conflicting/stale edits are rejected instead of silently overwriting local changes. All applied changes are audit logged and reversible.

## Envelope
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

## Proposed capability groups
Read: get_state, list_tokens, get_public_projection.
Preview: validate_batch, preview_changes.
Write: move_token, move_tokens_batch, set_token_properties, add_token, update_annotation, apply_changes, undo.
Export: preview_player_png, export_player_png.

Use allow-listed operations, field-level authorization, schema checks, bounds/finite-number validation, maximum batch size, strict request ID deduplication, and an audit log. Player damage/healing and rule resolution require confirmed DM input; never infer dice results.

## Authorization and security
Require authenticated transport to a restricted endpoint. Protect credentials via OS user-level secret storage or ignored local environment file. Never store tokens in repository, URLs, exported PNG, or application logs. Keep filesystem reads restricted to approved encounter asset directories. Use explicit user approval for privileged changes. Limit request size and defend against arbitrary path traversal.

An external ChatGPT connector/tunnel requires separate security review and end-to-end verification. Existing Mystaria gateway does not establish Battleboard access.

## Acceptance tests
- Reject unknown token IDs, invalid coordinates, stale revisions, prohibited field changes, nonfinite numbers, and oversized batches.
- Atomic batch failure leaves state unchanged.
- Preview is non-mutating and returns proposed diff.
- Successful writes update revision and undo history.
- Unauthorized caller cannot read DM state or write.
- Reconnecting after lost response cannot double-apply a request ID.
- Remote smoke test is required before claiming ChatGPT can directly move a token.
