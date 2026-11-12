# Development Handoff

**Checked:** November 11, 2026 (America/Chicago)  
**Repository:** https://github.com/MyStalker/fantasia-battleboard (private)  
**Foundation:** PRs [#1](https://github.com/MyStalker/fantasia-battleboard/pull/1) and [#2](https://github.com/MyStalker/fantasia-battleboard/pull/2) merged.  
**State engine:** PR [#3](https://github.com/MyStalker/fantasia-battleboard/pull/3) merged.  
**Manual editor:** PR [#4](https://github.com/MyStalker/fantasia-battleboard/pull/4) merged.  
**Follow-up branch:** `feat/region-editing-and-grid-snap`

## Current checkpoint

The offline editor runs on localhost and drives the revisioned Python encounter engine. It supports draggable tokens and numeric position, footprint, altitude, HP, and AC edits. The arena has a replaceable background, editable dimensions and scale, a grid, zoom and pan, and draggable rectangular or circular terrain regions with optional custom colors. Token and terrain snapping are independent. Token portrait crops are stored with the encounter. Changes are saved automatically and support undo and redo.

Use the [manual editor guide](docs/MANUAL_EDITOR.md) for launch and file handling. The [state engine guide](docs/STATE_ENGINE.md) documents the engine commands and recovery.

## Verified on Windows

- `py -3.10 -m unittest discover -s tests` and `python -m unittest discover -s tests` passed all 33 tests on Python 3.10.11 and 3.15.2.
- Follow-up browser checks verified independent snapping, free dragging, circular terrain bounds, custom color, undo/redo, and persistence of both terrain and snap preferences on reload.
- Browser checks verified token drag, exact coordinate display, HP and altitude changes, undo/redo, map replacement without coordinate changes, grid scale, terrain elevation edits, and portrait upload and cropping.
- After stopping and restarting the editor, the browser reopened the moved token at its exact saved X/Y coordinates and displayed the saved map, terrain, scale and portrait crop. Automated HTTP tests also cover asset replacement, resizing, origin checks, and invalid artwork.
- A Windows artwork upload into a deeply nested temporary path exposed a temporary filename length issue. The atomic writer now uses a short temporary filename. Browser artwork checks were repeated successfully using the local workspace save.

## Next milestone

Build the separate, allowlisted player projection for [Milestone 3](docs/ACCEPTANCE_CRITERIA.md#m3-player-export). The current board renders DM state and should be treated as the private DM view. Begin with negative tests for token visibility, names, stats, portraits, map backgrounds and terrain. Then make preview and PNG export use the same projection.

Use Chat High for projection and visibility decisions and Work GPT-6.1 Sol High for implementation and leak testing. Follow the merge and backup policy in [README.md](README.md#development-policy).
