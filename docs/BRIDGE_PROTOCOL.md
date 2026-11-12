# ChatGPT Bridge Protocol

The opt-in local bridge reads token details and queues token edits for DM approval. The remote MCP adapter supports a narrower movement workflow through OpenAI Secure MCP Tunnel.

<a id="use-the-local-move-bridge"></a>

## Use the local bridge

From the Battleboard repository folder, start a synthetic encounter in PowerShell. Restart an older editor process to load the updated bridge.

```powershell
py -3.10 -m battleboard.editor --demo --file local-data/bridge-edits-demo.json --port 8766 --bridge-key-file local-data/move.bridge-key --open
```

This starts the DM editor on port 8766 and the bridge listener on port 8767. The editor creates the key file if needed. Keep it in the local ignored directory. The bridge stays off when the editor starts without `--bridge-key-file`. The same launch flags can be used with another encounter file.

In ChatGPT Work on the same computer, ask to move Scout two squares east or describe a group of token edits. Work reads the board and queues a proposal through the local client. Open **Bridge proposals** in the DM editor and review the before-and-after values and portrait previews. Choose **Approve proposal** or **Reject proposal**. Use **Refresh proposals** if the panel was already open when a request arrived.

**Accept all proposals** applies up to 16 reviewed proposals in a single save and undo step. It requires the displayed proposal list to match the pending queue. If edits conflict or change the reviewed result, the editor reports the conflict. Reject a conflicting proposal or request one combined proposal with the intended final values.

### Local client

```powershell
$board = py -3.10 -m battleboard.bridge_client read | ConvertFrom-Json
$proposal = py -3.10 -m battleboard.bridge_client propose --encounter $board.encounter_id --revision $board.revision --token scout --x 7.5 --y 6.5 | ConvertFrom-Json
py -3.10 -m battleboard.bridge_client status $proposal.request_id
```

Use the encounter UUID, revision, and token ID returned by `read`. Coordinates are absolute token-center positions in squares. The client defaults to port 8767 and `local-data/move.bridge-key`. Pass `--port` or `--key-file` before the subcommand to match another launch.

### Export the player PNG

```powershell
py -3.10 -m battleboard.bridge_client export-player-png local-data/battleboard-player.png
```

This saves the current player-visible board using the same renderer and default grid setting as Player preview. The command requires Node.js 22.4 or newer and Chrome. It detects standard Chrome installations on Windows. Use `--chrome` to specify another Chrome executable.

The editor port defaults to the bridge port minus one. If your ports are not consecutive, pass `--editor-port` after `export-player-png`. The command verifies that both listeners refer to the same encounter and revision, then prints the saved path and image dimensions. PNG creation is local and leaves the encounter unchanged.

### Propose token edits

For multiple edits in a single proposal, pass JSON to `propose-edits` through stdin or use `propose-edits --file proposal.json`. The client creates a request UUID if one is omitted. Provide your own UUID when you need to retry the exact request.

```powershell
$board = py -3.10 -m battleboard.bridge_client read | ConvertFrom-Json
@{
    request_id = [guid]::NewGuid().ToString()
    encounter_id = $board.encounter_id
    expected_revision = $board.revision
    operations = @(
        @{ type = 'update_token'; token_id = 'scout'; changes = @{ hp_delta = -10 } }
        @{ type = 'update_token'; token_id = 'wyvern'; changes = @{ visibility = @{ token = 'dm' } } }
        @{ type = 'add_token'; token = @{ id = 'scout-reinforcement'; name = 'New Scout'; x = 17.5; y = 12.5 } }
    )
} | ConvertTo-Json -Depth 8 | py -3.10 -m battleboard.bridge_client propose-edits
```

| Operation | Fields |
| --- | --- |
| `add_token` | `token` with a unique `id`, `name`, `x`, and `y`. Optional token fields are the same as for updates except `hp_delta`. New tokens default to a 1 × 1 ground footprint at altitude 0 and player visibility enabled. |
| `update_token` | `token_id` and `changes` with any of `name`, `x`, `y`, `absolute_z_ft`, `support`, `hp`, `hp_delta`, `ac`, `footprint`, `visibility`, `portrait_asset_id`, and `portrait_crop`. |
| `remove_token` | `token_id`. Removing the active token clears the active turn marker. |

Altitude is in feet. Use `support` of `ground`, `terrain`, `air`, or `null` when changing how a token is supported. HP uses `current` and `max`. An update can set either or both, or use `hp_delta` against the current value. Footprint uses `w` (width) and `h` (depth) in squares. Visibility accepts `player` or `dm` for any of `token`, `name`, `portrait`, `hp`, `ac`, and `altitude`.

Run `py -3.10 -m battleboard.bridge_client stage-portrait "path\to\portrait.png"` to upload a local file. Use the returned `portrait_asset_id` in an add or update operation. You can also reuse a portrait ID returned by `read`, clear it with `null`, or set a crop with `x` and `y` from 0 to 1 and `zoom` from 1 to 4. Replacement artwork inherits the previous portrait visibility by default. Explicit `visibility.portrait` can reveal or hide it. The CLI accepts normalized RGB/RGBA PNG directly and converts other PNG, JPEG, WebP, or GIF files when Pillow is installed.

### Local boundary

- The bridge listens on 127.0.0.1 and accepts authenticated token reads, portrait staging, token proposals, and status checks. The DM editor has a separate listener for approval and rejection.
- A proposal uses the current encounter and revision and can contain up to 24 token edits. A committed edit makes outstanding proposals stale. Unreviewed proposals and unused staged portraits expire after 10 minutes. The queue and staging end when the editor stops.
- Retrying the same proposal with the same request UUID returns its receipt while retained. Reusing an ID with a different payload is rejected. Applied receipts can also be recovered from the bounded save history after restart.
- Approval commits a validated batch as one undoable edit. If accepting every proposal would exceed the engine's 100-operation limit, submit smaller batches for approval.
- This listener is for the trusted local desktop. Keep the DM listener local and separate from any future connector. A remote connection requires its own integration and verification.

## Connect from remote ChatGPT

Start with a dedicated demo encounter and bridge key. From the repository directory, run:

```powershell
py -3.10 -m battleboard.editor --demo --file local-data/remote-mcp-demo.json --port 18866 --bridge-port 18867 --bridge-key-file local-data/remote-mcp-demo.bridge-key --open
```

Create a separate tunnel in [Platform tunnel settings](https://platform.openai.com/settings/organization/tunnels), associated with your Platform organization and the intended ChatGPT workspace. Download or locate [OpenAI tunnel-client](https://github.com/openai/tunnel-client/releases/latest) and obtain a runtime API key with Tunnels Read and Use. Use the command below from the repository directory, with the executable path and dedicated tunnel ID substituted. Enter the runtime key at the masked prompt.

```powershell
$tunnelClient = 'C:\path\to\tunnel-client.exe'
$tunnelId = 'tunnel_replace_with_battleboard_id'
$board = py -3.10 -m battleboard.bridge_client --port 18867 --key-file local-data/remote-mcp-demo.bridge-key read | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or -not $board.encounter_id) { throw 'Start the dedicated Battleboard demo first.' }
$mcpCommand = "py -3.10 -u -m battleboard.remote_mcp --port 18867 --key-file local-data/remote-mcp-demo.bridge-key --encounter $($board.encounter_id)"
$key = Read-Host 'OpenAI tunnel runtime API key' -AsSecureString
$previousKey = $env:CONTROL_PLANE_API_KEY
try {
    $env:CONTROL_PLANE_API_KEY = [System.Net.NetworkCredential]::new('', $key).Password
    & $tunnelClient run --control-plane.tunnel-id $tunnelId --mcp.command "command=$mcpCommand" --health.listen-addr 127.0.0.1:0
} finally {
    $env:CONTROL_PLANE_API_KEY = $previousKey
    $key.Dispose()
}
```

In [ChatGPT Plugins](https://chatgpt.com/plugins), add a custom MCP server named **Fantasia Battleboard**. Select **Tunnel**, choose the dedicated tunnel, and select **No authentication** for the stdio adapter. Access to the hosted tunnel is controlled by its OpenAI organization and workspace associations. Keep the editor and tunnel-client running while you test. See the [Secure MCP Tunnel guide](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels) for current permissions and setup.

1. In a new chat with the plugin selected, ask it to read the demo board using `read_board`.
2. Ask it to propose moving Scout one square right. Confirm the result is **pending** and verify the coordinates under **Bridge proposals** in the local editor.
3. Approve the proposal in the editor. Ask ChatGPT to verify the resulting receipt with `proposal_status`.

The adapter binds each process to the explicit encounter UUID passed at startup and calls only the authenticated loopback bridge. It exposes token IDs, names, position, altitude, footprint, and board dimensions to the configured DM connection. It can queue one horizontal move and read its receipt. Approval, other edits, artwork, PNG export, arbitrary file access, and shell execution stay outside the remote tool list.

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
