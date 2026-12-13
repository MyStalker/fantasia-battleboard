# ChatGPT Bridge Protocol

The opt-in local bridge reads token details and applies token edits immediately. The remote MCP adapter supports direct moves, object placement, and token type changes through OpenAI Secure MCP Tunnel.

<a id="use-the-local-move-bridge"></a>

## Use the local bridge

From the Battleboard repository folder, start a synthetic encounter in PowerShell. Restart an older editor process to load the updated bridge.

```powershell
py -3.10 -m battleboard.editor --demo --file local-data/bridge-edits-demo.json --port 8766 --bridge-key-file local-data/move.bridge-key --open
```

This starts the DM editor on port 8766 and the bridge listener on port 8767. The editor creates the key file if needed. Keep it in the local ignored directory. The bridge stays off when the editor starts without `--bridge-key-file`. The same launch flags can be used with another encounter file.

In ChatGPT Work on the same computer, ask to move Scout two squares east or describe a group of token edits. Work reads the board and applies the edits through the local client. The editor refreshes to show saved edits when no form draft, drag, or dialog is active. Use **Undo** for one saved change or **Undo history** to restore several changes at once.

### Local client

```powershell
$board = py -3.10 -m battleboard.bridge_client read | ConvertFrom-Json
$edit = py -3.10 -m battleboard.bridge_client move --encounter $board.encounter_id --revision $board.revision --token scout --x 7.5 --y 6.5 | ConvertFrom-Json
py -3.10 -m battleboard.bridge_client status $edit.request_id
```

Use the encounter UUID, revision, and token ID returned by `read`. Coordinates are absolute token-center positions in squares. The client defaults to port 8767 and `local-data/move.bridge-key`. Pass `--port` or `--key-file` before the subcommand to match another launch.

### Export the player PNG

```powershell
py -3.10 -m battleboard.bridge_client export-player-png local-data/battleboard-player.png
```

This saves the current player-visible board using the same renderer and default grid setting as Player preview. The command requires Node.js 22.4 or newer and Chrome. It detects standard Chrome installations on Windows. Use `--chrome` to specify another Chrome executable.

The editor port defaults to the bridge port minus one. If your ports are not consecutive, pass `--editor-port` after `export-player-png`. The command verifies that both listeners refer to the same encounter and revision, then prints the saved path and image dimensions. PNG creation is local and leaves the encounter unchanged. Player PNGs and recap ZIPs do not embed tactical recovery metadata. Use the editor’s DM-private recovery control for recoverable PNGs; legacy exported files may contain private tactical data.

### Export a combat sequence

The **export_combat_recap** remote tool takes `cadence` (`turn` or `round`), optional recap `round` number, and
optional `view` (`overhead` or `side`). Omit the round to export the whole recorded combat. The tool saves a ZIP under
the key file's `exports` folder and returns the local path, image count, and recording coverage. Restart the tunnel
after updating the MCP server so it can advertise the new tool.

The local bridge can produce the same ZIP. Omit `--round` for the entire recorded combat.

```powershell
py -3.10 -m battleboard.bridge_client export-player-recap local-data/battleboard-recap.zip --cadence turn --round 1 --view side
```

### Reuse presets and preview a hypothetical

ChatGPT can call `list_saved_presets`, `export_saved_preset`, and `import_saved_preset`. For token imports,
pass the preset ID and optional X/Y coordinates. Encounter imports return a link to a separate copy.
The tunnel stays attached to the opted-in encounter.

`preview_burst` draws a temporary effect and returns a DM board screenshot with the contacted tokens.
For chat usage and a short Project instruction, see [Fantasia Battleboard in ChatGPT](CHATGPT_BATTLEBOARD.md). For a fireball, supply a 20-foot
radius and the target token ID. The center uses the nearest grid intersection and the target's altitude.
Contact uses the board's footprint and elevation rules. It does not apply damage, saves, or cover rules.
A new preview replaces the current one. `clear_hypothetical` removes it. Committed edits also clear it.
Restart the tunnel so the remote connector discovers the tools.

### Apply token edits

For multiple edits in one saved change, pass JSON to `apply-edits` through stdin or use `apply-edits --file edits.json`. The client creates a request UUID if one is omitted. Provide your own UUID when you need to retry the exact request.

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
} | ConvertTo-Json -Depth 8 | py -3.10 -m battleboard.bridge_client apply-edits
```

| Operation | Fields |
| --- | --- |
| `add_token` | `token` with a unique `id`, `name`, `x`, and `y`. Optional token fields are the same as for updates except `hp_delta`. New tokens default to a 1 × 1 ground footprint at altitude 0 and player visibility enabled. |
| `update_token` | `token_id` and `changes` with any of `name`, `kind`, `hide_name`, `out_of_combat`, `x`, `y`, `absolute_z_ft`, `support`, `hp`, `hp_delta`, `ac`, `footprint`, `visibility`, `portrait_asset_id`, and `portrait_crop`. |
| `remove_token` | `token_id`. Removing the active token clears the active turn marker. |

Altitude is in feet. Use `support` of `ground`, `terrain`, `air`, or `null` when changing how a token is supported. HP uses `current` and `max`. An update can set either or both, or use `hp_delta` against the current value. Footprint uses `w` (width) and `h` (depth) in squares. Visibility accepts `player` or `dm` for any of `token`, `name`, `portrait`, `hp`, `ac`, and `altitude`.

Token `kind` defaults to `character`. Use `object` for a rectangular prop. Object reads and edit receipts omit combat stats, altitude, and support. Object edits can change location, footprint, artwork, name, and corresponding visibility. Switching back to `character` restores access to saved stats.

Set an object's `hide_name` to `true` to omit its name and initial from both maps. The editor and bridge retain its name for selection. Setting it to `false` restores the DM label and honors the saved player visibility.

Run `py -3.10 -m battleboard.bridge_client stage-portrait "path\to\portrait.png"` to upload a local file. Use the returned `portrait_asset_id` in an add or update operation. You can also reuse a portrait ID returned by `read`, clear it with `null`, or set a crop with `x` and `y` from 0 to 1 and `zoom` from 1 to 4. Replacement artwork inherits the previous portrait visibility by default. Explicit `visibility.portrait` can reveal or hide it. The CLI accepts normalized RGB/RGBA PNG directly and converts other PNG, JPEG, WebP, or GIF files when Pillow is installed.

### Local boundary

- The bridge listens on 127.0.0.1 and accepts authenticated token reads, portrait staging, direct token edits, and receipt checks.
- An edit uses the current encounter and revision and can contain up to 24 token operations. Each valid batch commits as one undoable change. Unused staged portraits expire after 10 minutes.
- Retrying an identical edit with the same request UUID returns its applied receipt while retained. Reusing an ID with a different payload is rejected. The bounded save history retains the applied revision across restarts.
- Old proposal writes are rejected so a client with outdated tool instructions cannot apply a move by mistake. Earlier applied receipts can still be read.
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

For an existing plugin, restart the editor and tunnel client, then refresh the plugin's tools before testing.

Use the read-only `measure_range` tool with two token IDs from `read_board`. It returns `projectile_ft`, `horizontal_ft`, signed `elevation_difference_ft`, and the measured board revision.

1. In a new chat with the plugin selected, ask it to read the demo board using `read_board`.
2. Ask it to move Scout one square right with `apply_move`. The result should be **applied**, and the local editor should show the new position. ChatGPT may prompt for its own tool approval.
3. Ask ChatGPT to verify the resulting receipt with `edit_status`. Use **Undo** in the editor to restore the previous position.

The adapter binds each process to the explicit encounter UUID passed at startup and calls only the authenticated loopback bridge. It exposes token IDs, names, types, position, character altitude, footprint, and board dimensions to the configured DM connection. Use `place_object` to add a named 1 × 1 prop at a token-center coordinate or `set_token_kind` to switch an existing token between Character and Object. Both use the latest revision from `read_board` and save immediately. Artwork and PNG export use the local editor or bridge client.

Use `set_object_name_hidden` to toggle an existing object's label. Use optional `hide_name` with `place_object` to set the label visibility when creating it.

Use `set_token_out_of_combat` with `out_of_combat: true` to mark an existing token with a red X or `false` to return it to combat. Read the current revision and exact token ID with `read_board` first. The local bridge accepts the same field in a token edit batch.

## Future connected capabilities

### Trust boundaries
The DM remains the Pathfinder referee. The local backend is the only state writer. Manual UI and bridge operations pass through engine validation. External network access requires an authenticated opt-in connection to a specific encounter.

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
Require authenticated transport to a restricted endpoint. Protect credentials via OS user-level secret storage or ignored local environment file. Never store credentials in repository files, URLs, exported PNGs, or application logs. Keep filesystem reads restricted to approved encounter asset directories. Limit request size and defend against arbitrary path traversal.

An external ChatGPT connector/tunnel requires separate security review and end-to-end verification. Existing Mystaria gateway does not establish Battleboard access.

### Acceptance tests
- Reject unknown token IDs, invalid coordinates, stale revisions, prohibited field changes, nonfinite numbers, and oversized batches.
- Atomic batch failure leaves state unchanged.
- Preview is non-mutating and returns proposed diff.
- Successful writes update revision and undo history.
- Unauthorized caller cannot read DM state or write.
- Reconnecting after lost response cannot double-apply a request ID.
- Remote smoke test is required before claiming ChatGPT can directly move a token.
