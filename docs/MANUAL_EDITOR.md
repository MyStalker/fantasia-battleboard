# Offline Manual Editor

From the repository root, launch the sample encounter in your default browser.

```powershell
py -3.10 -m battleboard.editor --demo --open
```

The sample is saved to `local-data/demo.json` and reopens with your edits on the next launch. To create or open your own encounter, omit `--demo` and supply its path.

```powershell
py -3.10 -m battleboard.editor --file "local-data/my-encounter.json" --open
```

The editor works offline with Python 3.10 or newer and a modern browser. Keep the terminal open while playing. Without `--open`, visit the printed address. Use `--port 8766` if the default port is in use. Press Ctrl+C in the terminal to stop the editor.

## Run an encounter

In **Terrain**, set **Terrain type** to Difficult terrain, Hazard, Wall, or Obstacle. Walls and obstacles have a blocking height above their elevation. Use **Range** to see whether the target has clear sight, cover, or fully blocked sight. The preview checks rays from the source's mid-height to the target's center and footprint corners at mid-height. Hazards are map markers for DM adjudication.

While dragging a token, its movement cost and any difficult-terrain surcharge appear beside it. After release, the map footer shows the saved cost. Each move follows a straight grid route between the starting and ending squares, with alternating diagonal costs calculated per move. Ground movement pays double for entered squares whose centers are inside difficult terrain at the token's elevation. Overlapping difficult regions count once. Flight bypasses difficult terrain, and vertical movement adds its elevation change. Use several drags to record a route with turns.

**Trails** shows or hides arrows for up to 64 moves. **Clear trails** clears the current movement record and can be undone. Initiative clears trails when the marked player's turn ends. Trails from other turns stay until then. Turn-by-turn recaps keep the outgoing turn's trails. Player PNGs include visible token trails and a recap of the last five shared moves. The recap reflects terrain that was shared when the move happened and respects the token's altitude visibility. ChatGPT can read recent movement and full costs through the DM bridge.

In **Effects**, choose **Cone** or **Line**, set a distance and direction, and place the template at a grid intersection. Direction 0 points east and 90 points south. The 90° cone and one-square-wide line use square-center coverage. They share the burst controls for highlighting touched tokens and round durations.

In **Conditions**, choose an icon, enter a name, and optionally set a duration in rounds. **Show countdown** controls the badge number independently of the duration. Sparkle, Wave, and Anchor can represent spells with custom names. Active badges appear on the DM map and in Initiative. Use **Player visibility → Conditions** to show or hide the badges next to the token's stats in the player PNG.

Open **Conditions** under a character to add or remove a condition. Leave its duration blank for an ongoing condition. In **Effects**, set **Rounds remaining** to time a burst or leave it blank for an ongoing effect. Timers count down when initiative wraps to a new round. Ending combat pauses the timers. An expired burst stops drawing and highlighting, and an expired condition drops out of Initiative. Both remain editable. Stepping back across a round boundary or using Undo restores the corresponding timers.

Click **Initiative** again or use **Close** to hide the tracker. You can use the board and editor while the tracker is open. Shared token portraits appear in both the tracker and the exported turn order. Player PNGs place compact labels around nearby tokens and use leader lines when needed to keep names and stats legible.

Open **Initiative**, choose a combatant, enter its initiative score, and click **Save score**. Use the arrows to adjust the order or click **Sort high to low**. Equal scores initially follow token order and can be reordered manually. **Start combat** begins Round 1. **Next turn** and **Previous turn** move through the list, and the round changes when the turn wraps. Objects and out-of-combat tokens are skipped. **End combat** clears the current turn and keeps the scores.

The player PNG includes the turn order and current turn below the map. Player visibility controls who is listed and which names and scores appear. A private combatant's turn appears as **Hidden combatant**. Initiative scores entered in the tracker are player-visible by default for visible tokens unless **Initiative score** was explicitly turned off under **Player visibility**.

Click **Side view** in the map toolbar to see the battlefield along the X axis, with elevation on the vertical axis. Terrain appears as ledges. Select a token on the map or in **Tokens** to see its absolute altitude, height above local ground, and whether it is grounded, on elevated terrain, or flying. Height above local ground uses the highest terrain surface beneath the token's center, with the arena datum as the fallback. Tokens with the same X position and elevation can overlap in this projection. Use the **Tokens** list to select either one.

In **Arena → Side view map**, upload an optional image and set its bottom and top elevations relative to the arena datum. The image spans the encounter's full X width. Its alignment is saved with the encounter and works with Undo. The side view and its artwork are available in the DM editor. Player preview and PNG export use the overhead view.

In **Side view**, set **Placement depth · Y**, choose **Add token**, **Add object**, or **Place burst**, then click the map. The click sets X and elevation for a token or sphere. Flat bursts appear at the 0 ft datum. Drag a token body or a burst's amber cross to move it while keeping its existing Y depth. Token drags update altitude and infer support from terrain. **Snap tokens** snaps elevation to the grid. Hold **Alt** to pan when starting over a token or burst.

Set **Height · ft** for any token in **Tokens**. A blank height uses one grid square. The side view draws from the token's base altitude to its full height. Teal marks melee reach and reachable targets. Amber marks projected burst coverage, and red highlights tokens touched by a burst with highlighting enabled. Highlights use actual depth and vertical extent in both views. Range distances use the tokens' base altitudes, and the melee check uses the nearest points on their bodies.

- **Tokens** — Add a token, drag it on the board, or select it by name to edit exact position, footprint, support, altitude, HP, and AC. The altitude field is in feet relative to the arena datum.
- **Out of combat** - Select any token, check **Out of combat**, and click **Save token**. The token stays in place with a red X. Player-visible tokens also show the X in the player PNG. Clear the checkbox and save to return the token to combat. Marking the active token clears its turn. The DM can still move the token and measure its distance to other tokens.
- **Objects** - Use **Add object**, or set an existing token's **Token type** to **Object** and save. Check **Hide name on maps** and save to remove the label and initial from the DM map and player PNG. The name stays in the token list. Objects use rectangular artwork and hide HP, AC, altitude, and support in the editor and player preview. Switch back to **Character** to show the round portrait and any saved stats again. Position, footprint, portrait crop, and player visibility remain editable for objects.
- **Arena** — Set arena dimensions or feet per square, and replace or clear the background. The map image fills the arena bounds. Existing token positions are preserved. If shrinking would cut off a token or terrain region, move or resize those objects first.
- **Terrain** - Use **Add rectangle** or **Add circle**. Drag a region on the map or select it in Terrain to edit its shape, position, size, elevation, color, and player visibility. A circle uses the top-left of its bounding square and a single diameter. Clear Custom color to use the elevation color. Regions display in list order.
- **Snap** — Use Snap tokens and Snap regions in the map toolbar. Token footprints align to grid squares and regions align by their top-left corner. The toggles are independent, start off by default, and are remembered by the browser for the editor address. They apply to dragging. Numeric fields still accept exact coordinates.
- **View** — Scroll to zoom, drag empty space to pan, or use Fit to recenter. Alt-drag pans anywhere. Grid, zoom, and pan are view controls.
- **Ruler** - Click Ruler and drag between squares to measure horizontal PF1e distance. Shift-drag or Shift-click adds a waypoint to the route. Use Clear ruler to start again or Escape to exit. See the [movement ruler guide](MOVEMENT_RULER.md) for diagonal costs and scope.
- **Range and reach** - Hover over a character to see its melee reach and teal outlines around tokens it can reach at their elevations. Set its reach up to 50 feet under Combat stats. Use Range to measure horizontal distance, elevation difference, and 3D distance, and check whether a target is within reach. For overlapping tokens, pick each endpoint in **Tokens** with **Use selected token for range**.
- **Effects** - Select **New burst**, enter a radius, and click **Place burst**. Move over the grid to preview it, then click to place or press Escape to cancel. **Highlight touched tokens** starts on and draws a red outline and tint on tokens that overlap covered squares. Select a placed burst to edit its radius or toggle, then click **Save burst**. Click **Remove burst** when it resolves. Placed bursts save with the encounter and support undo.

Under **Effects**, choose **Sphere** and enter its **Center elevation** in feet relative to the arena datum. The amber shading shows the sphere at its center elevation. With **Highlight touched tokens** enabled, the red highlight accounts for each token's elevation using the same 3D grid distance as Range. Choose **Flat burst** for the horizontal template. Existing bursts open as flat bursts.

Both shapes snap the origin to a grid intersection and count to the far edge of each covered square. A token can overlap a covered square partially. The DM accounts for cover. Bursts and their highlights appear in the DM editor. [Pathfinder area rules](https://legacy.aonprd.com/coreRuleBook/magic.html#area)
- **Portraits** — Upload artwork for the selected token. Set center X/Y and zoom, then save the crop. Cropping changes metadata and leaves the stored image intact.
- **History** - Use Ctrl+Z to undo and Ctrl+X to redo one saved change. Use **Undo history** to roll back several saved changes in one save. Redo restores those changes one at a time. History includes manual and bridge edits, and a batch counts as one change. Editable fields keep their usual keyboard shortcuts. Dragging a token or region saves on release. Inspector fields save when you press the panel's Save button.

## Import files directly

In **Saved tokens & encounters**, click **Browse files…** or drag a file onto the drop area. Select an existing
token preset JSON from the local preset folders to add a copy at the center of the battlefield. Token exports use
the saved name as the filename, with a number for duplicates. Older ID-named files still work. Token JSON
files use portraits from the local preset artwork folder.

Click **Download encounter ZIP** in the same dialog to create a portable copy of the current battlefield,
including its portraits and map artwork. Browse for or drop that ZIP on another Battleboard installation,
then click **Open imported encounter**. Bundles preserve the current encounter and initiative without undo or
recap history. They contain DM-only information and artwork.

## Reuse tokens and encounters

Open **Saved tokens & encounters** and select the type and folder. To export a token, select it on the board first.
A token export retains its current statistics, dimensions, conditions, and portrait. The saved name defaults to
the token's name. Enter a name for encounter exports. **Export folder** can create a folder or use the one you
are browsing. Files are stored under `presets/tokens` and `presets/encounters` beside the encounter save.

**Import selected** places a token at the center. Move it as usual. For an encounter, click **Open imported encounter**
to edit a separate copy of the saved scene. Encounter presets preserve the current battlefield, artwork, and initiative.

## Share a player map

Choose **Overhead** or **Side view** under **Map view** in Player preview. The side view uses shared altitude and token height. To include the uploaded side map, enable **Show side map to players** and save its alignment under **Arena**.

Mark one character as **Player token for round HP** and save the token. In **Initiative**, enable **Per round HP** to see the damage and healing accumulated from the start of that player's last turn to the start of their next turn. The completed interval appears as their turn begins. Leave the checkbox off for per-turn HP. In Player preview, **Turn by turn** and **Round by round** choose the HP interval for the current PNG independently of the editor setting. To export a sequence, expand **Export combat sequence** in Player preview. Choose a saved round or **Entire combat**,
then select **One per turn** or **One per round**. **Build PNG ZIP** prepares the numbered PNGs in the selected map
view. **Download PNG ZIP** saves the archive. Turn images show the battlefield and HP at the end of each turn,
including a snapshot of the current turn if combat is still underway. Round images show the last frame in each
round and the total damage and healing during that round. Recap rounds close when initiative reaches the marked
player or, if no player is marked, when the numbered initiative round changes. The opening group can be shorter
if the player acts later in the initiative order.

Recap history is saved with the encounter, independently of the undo limit. Starting combat begins a new recap.
Download the previous combat before starting another. A combat that was already in progress when recording became
available can only include turns recorded from that point onward. Each rendered image uses the player visibility settings saved at the time of that frame.
Player preview and player recap ZIPs no longer include tactical recovery metadata.
**Older exported PNGs and recap ZIPs may contain private data; do not share them
without re-exporting from a fixed version.** Existing shared copies cannot be
recalled by this update.

For recoverable tactical PNGs, select **DM recovery PNG (private)** in the main editor.
The DM-private file embeds hidden tokens, exact HP, footprint and height,
conditions, terrain dimensions, effects, visibility and initiative. It is not
safe to share. Portrait files, maps, DM notes, movement trails, undo and recap
history are omitted; use complete save plus assets/logs and .bak for full
recovery. Player PNGs cannot restore an encounter.

Use **Recover from PNG** in the editor to create a separate encounter file next to your current save. The editor
shows an **Open recovered encounter** link that opens the recovered board in a separate tab. To reopen an earlier
recovery, use `/recovered/<id>/` on your Battleboard address, where `<id>` comes from `recovered-<id>.json`.
You can also import and open a PNG in one step from the command line:

```powershell
py -3.10 -m battleboard.editor --restore-png map.png --file local-data/recovered.json --port 18868 --open
```

Use the original DM-private recovery PNG (or a legacy recovery export). Screenshots and re-encoded copies can lose its backup metadata.

**Player preview** offers **Crop to tokens** and **Legend**. Crop uses the visible tokens' footprints with a two-square margin. Enable **Show template to players** in **Effects** to include an active spell template in the PNG. **DM notes** stay in the token editor.

Health bars on both DM views and the player export shade net HP loss in red or net gain in green. The export also shows separate damage and healing totals for tokens with shared HP. Live changes accumulate until **Clear trails** is pressed or initiative moves forward past the marked player's turn, even when no tokens moved. Undo restores the saved changes. Private changes are visible to the DM. Recorded turn and round recaps retain their historical totals.

1. In **Tokens**, open **Player visibility** to choose which details to include, then click **Save visibility**. An unnamed token without a visible portrait appears as a question mark. Altitude and flight share one control.
2. In **Terrain**, use **Show region to players** and save the region. The exported region includes its elevation and appearance.
3. In **Arena**, use **Show background to players** to control whether the whole map image appears, including any markings in the artwork.
4. Open **Player preview** and inspect the map. Click **Download PNG** to save the image displayed in the preview. Close and reopen the preview after making changes.

New tokens and their details, new terrain, and first-time artwork uploads are visible by default. Existing items use their saved visibility settings. Artwork replacements and reuploads after clearing an image inherit the prior visibility choice. The preview fits the full arena and follows the Grid toggle. Large arenas can make labels too small to show at full-map scale. The downloaded file is a snapshot of what you approved when you opened the preview.

## Files and limits

Each save is a JSON file. Copy its sibling `.json.assets` directory with it to keep uploaded artwork available. The adjacent `.bak` file is the previous valid save for the [recovery procedure](STATE_ENGINE.md#save-and-recovery). Retain it when making a backup. Keep these files local because they contain the DM encounter and its history.

The browser decodes the selected image and creates a PNG up to 2048 pixels on its longest side. Animated images use a single frame. Background replacement and portrait removal retain artwork files for undo and recovery. Existing state-engine saves open in this editor. An older build may reject a save with portrait crop, a circular region, or a custom region color.

The editor binds to the local machine. Share the exported PNG with players. The editor and save files contain the complete DM board.
