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

## Ruleset foundation smoke (disposable encounters)

- Start the old Pathfinder launcher and verify its existing board still opens
  with PF ruler/AC/reach controls. New **New encounter** defaults to Mystaria;
  select Pathfinder as an alternative. Open both new independent saves.
- On Mystaria verify AC, reach, PF ruler/range and PF effect tab are absent.
  Drag a token: coordinates change, but no PF movement cost is recorded.
  Edit manual Health and status labels; enter initiative and manually advance.
  Reload, undo, redo, save bundle, import preset and recover PNG identity.
- Starting the new Mystaria launcher uses a different file and port. An
  existing PF save opened with `--ruleset mystaria` must fail without rewriting
  it. Do not use a real campaign save for the smoke.
- For a separately configured test bridge, read tagged ruleset and check PF
  attack/turn/range reject on Mystaria while generic dice and manual positioning
  work. Do not attach a new board to a live Portia/Slate adapter until reviewed.

## Status buildup smoke (disposable Mystaria save)

- Use a qualifying Hero with 200 maximum and 30 current Health. Confirm thresholds
  50 and 100, apply two qualifying contacts, and verify separate clock refresh.
- Reduce severity, clear only buildup, and verify the active badge remains until
  ending its effect. Save, reload and undo on the synthetic board.

## Pressure and maneuver smoke (disposable Mystaria save)

- Enter net Pressure of four with known Agility and Reflex. Verify the three-point
  cap and Trapped in the review. Try a trip with the adjusted Agility below Poise.
- Preview without an effect, then supply a DM effect and optional condition label.
  Confirm once, reload, undo, and verify that a failed check adds no label.

## Direct attack smoke (disposable Mystaria save)

- Commit a Quick Attack, preview a direct physical attack against a synthetic
  target, and compare the totals and pool changes before confirming.
- Natural 20 prompts for confirmation. Check post-armor doubling, exact
  reserve activation, overflow pause and undo/reload. Switch to mixed damage
  and verify the energy ruling pauses the preview, then applies once when supplied.
  Verify PF behavior on a separate disposable save.

## Action economy smoke (disposable Mystaria save)

- Record initiative d20 + Agility, resolve a tie with manual order, and Start.
- In Actions preview Quick/Full, commit Dash plus a Quick Attack, then interrupt
  and resolve the action. Verify blocked advancement, spend once, and round wrap.
- Verify player confirmation, manual hold, undo/reload, and no Actions tab on PF.

## Combatant resource smoke (disposable Mystaria save)

- Select a character and Combatant tab; leave unknown stats blank. Save a synthetic
  qualifying Hero (310 maximum Health, 310 reserve, dormant), personal mana and a
  separately named implement reserve. Verify red/gold/blue bars on the map and side.
- Adjust each pool; verify undo/redo, reload and player visual flags. Confirm a 316
  post-mitigation hit rejects and a 317 hit records Break without Health loss.
- Verify a PF board has no Combatant tab and unchanged HP/AC behavior. No live
  data migration or adapter refresh is part of this source-stage check. Existing
  embedded tactical recovery PNG data remains private.

## Movement ledger smoke (disposable Mystaria save)

Set a DM table ruling (free ordinary movement and manual cost for this fixture),
start initiative, select a test actor and commit ordinary, Dash or Double Dash.
Preview a captured drag waypoint, enter a cost and adjudication note, confirm
position is unchanged until commit, then confirm budget decreases once.
Reject overspend. Check normal drag correction and forced/teleport displacement
do not spend ordinary movement. Advance/revisit the same numbered turn and
verify it retains expenditure; new turn starts uncommitted. Reload/undo/redo,
check tactical recovery retains numerical ledger. Retain no private movement
path/ruling notes in tactical recovery metadata; source filtering PR #50 remains
deferred. Test explicit bridge preview/approval and request retry on disposable
boards. Do not run on a real encounter.

## Verify a release

Run these from the Battleboard folder in PowerShell.

```powershell
py -3.10 -m unittest discover -s tests
node --test tests/*.mjs
py -3.10 -m battleboard.performance_smoke --tokens 64 --terrain 128 --turns 96 --attacks
```

The performance command creates and removes a temporary synthetic save; compare its descriptive timings with [the source-stage benchmark](../PERFORMANCE_READINESS.md), not a fixed platform threshold. It checks attack totals, revision handling, backups and recovery without using campaign data.

1. Launch a disposable encounter. Move a token and change its HP. Restart and verify both edits persist.
2. Use Undo after restart and verify the HP change rolls back. Redo and verify it reapplies.
3. On a disposable save with a `.bak`, simulate a damaged primary and use
   [backup recovery](STATE_ENGINE.md#save-and-recovery) to verify the previous committed state opens.
4. Export an encounter ZIP and re-import it. Verify the copy opens separately with its artwork.
5. Export and recover a PNG. Verify exact positions, HP, terrain, and initiative in the recovered copy.
   Original exported PNGs contain DM tactical data in metadata.
6. For a connected release, verify a board read and a reversible burst with its screenshot from ChatGPT.
   Use a disposable encounter for write tests.
