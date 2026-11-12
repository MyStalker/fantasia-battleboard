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

- **Tokens** — Add a token, drag it on the board, or select it by name to edit exact position, footprint, support, altitude, HP, and AC. The altitude field is in feet relative to the arena datum.
- **Arena** — Set arena dimensions or feet per square, and replace or clear the background. The map image fills the arena bounds. Existing token positions are preserved. If shrinking would cut off a token or terrain region, move or resize those objects first.
- **Terrain** — Drag a region on the map or select it in Terrain. Choose Rectangle or Circle and edit its position, size, and elevation. A circle uses the top-left of its bounding square and a diameter. Use the color picker to set a custom color, or clear Custom color to use the elevation color. Regions display in list order.
- **Snap** — Use Snap tokens and Snap regions in the map toolbar. Token footprints align to grid squares and regions align by their top-left corner. The toggles are independent, start off by default, and are remembered by the browser for the editor address. They apply to dragging. Numeric fields still accept exact coordinates.
- **View** — Scroll to zoom, drag empty space to pan, or use Fit to recenter. Alt-drag pans anywhere. Grid, zoom, and pan are view controls.
- **Portraits** — Upload artwork for the selected token. Set center X/Y and zoom, then save the crop. Cropping changes metadata and leaves the stored image intact.
- **History** — Use Ctrl+Z to undo and Ctrl+X to redo committed board changes. Editable fields keep their usual keyboard shortcuts. Dragging a token or region saves on release. Inspector fields save when you press the panel's Save button.

## Files and limits

Each save is a JSON file. Copy its sibling `.json.assets` directory with it to keep uploaded artwork available. The adjacent `.bak` file is the previous valid save for the [recovery procedure](STATE_ENGINE.md#save-and-recovery). Retain it when making a backup. Keep these files local because they contain the DM encounter and its history.

The browser decodes the selected image and creates a PNG up to 2048 pixels on its longest side. Animated images use a single frame. Background replacement and portrait removal retain artwork files for undo and recovery. Existing state-engine saves open in this editor. An older build may reject a save with portrait crop, a circular region, or a custom region color.

The editor binds to the local machine and shows the complete DM board. Player-safe PNG export is the next milestone.
