# Windows setup and release checks

## Start and restart

Install Python 3.10 with the Windows Python launcher enabled. Open the Battleboard folder in File Explorer and
double-click **Start-Battleboard.cmd**. Keep the console open. If the browser does not open, visit
[Battleboard](http://127.0.0.1:18866/).

On a fresh installation, the launcher creates `local-data/encounter.json` and starts offline. If
`local-data/remote-mcp-demo.json` exists, the launcher opens that encounter with its local bridge.
Remote ChatGPT uses the separate [tunnel setup](BRIDGE_PROTOCOL.md#connect-from-remote-chatgpt).
Chrome and Node.js are needed for bridge screenshot and PNG rendering.

To restart, press **Ctrl+C** in the launcher window, close it if it prompts you to press a key, and
double-click **Start-Battleboard.cmd** again. If the launcher reports a port already in use, check
whether the board is already open at the address above.

## Verify a release

Run these from the Battleboard folder in PowerShell.

```powershell
py -3.10 -m unittest discover -s tests
node --test tests/*.mjs
```

1. Launch a disposable encounter. Move a token and change its HP. Restart and verify both edits persist.
2. Use Undo after restart and verify the HP change rolls back. Redo and verify it reapplies.
3. On a disposable save with a `.bak`, simulate a damaged primary and use
   [backup recovery](STATE_ENGINE.md#save-and-recovery) to verify the previous committed state opens.
4. Export an encounter ZIP and re-import it. Verify the copy opens separately with its artwork.
5. Export the player preview and both overhead/side recap ZIPs with a synthetic hidden token.
   Inspect PNG chunks: no iTXt/tEXt/zTXt/eXIf tactical data; player file must reject recovery.
   For the production renderer regression (including recap), run:
   ```powershell
   $env:BATTLEBOARD_TEST_CHROME = "C:\Program Files\Google\Chrome\Application\chrome.exe"
   py -3.10 -m unittest discover -s tests -p test_export_browser.py -v
   Remove-Item Env:BATTLEBOARD_TEST_CHROME
   ```
   Then use **DM recovery PNG (private)** and recover that PNG separately. Check private filename,
   exact positions, HP, terrain, and initiative in the recovered copy. Keep the recovery file
   private. Old player exports and recaps may also contain private recovery metadata.
6. For a connected release, verify a board read and a reversible burst with its screenshot from ChatGPT.
   Use a disposable encounter for write tests.
