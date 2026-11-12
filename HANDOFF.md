# Development Handoff

**Checked:** November 11, 2026 (America/Chicago)  
**Repository:** https://github.com/MyStalker/fantasia-battleboard (private)  
**Foundation:** PRs [#1](https://github.com/MyStalker/fantasia-battleboard/pull/1) and [#2](https://github.com/MyStalker/fantasia-battleboard/pull/2) merged.  
**State engine:** PR [#3](https://github.com/MyStalker/fantasia-battleboard/pull/3) merged.  
**Manual editor:** PR [#4](https://github.com/MyStalker/fantasia-battleboard/pull/4) merged.  
**Manual editor follow-ups:** PRs [#5](https://github.com/MyStalker/fantasia-battleboard/pull/5) and [#6](https://github.com/MyStalker/fantasia-battleboard/pull/6) merged.  
**Player export branch:** `feat/player-safe-export`

## Current checkpoint

The offline editor runs on localhost and drives the revisioned Python encounter engine. Player preview builds an allowlisted snapshot from the saved state and supplies only approved artwork to the shared renderer. The preview and download use the same PNG. Missing visibility defaults to private. The manual editor retains token and terrain editing, snapping, autosave, and undo/redo.

Use the [manual editor guide](docs/MANUAL_EDITOR.md) for launch and file handling. The [state engine guide](docs/STATE_ENGINE.md) documents the engine commands and recovery.

## Verified on Windows

- `py -3.10 -m unittest discover -s tests` and `python -m unittest discover -s tests` passed all 37 tests on Python 3.10.11 and 3.15.2. All four browser modules passed Node syntax checks.
- Browser checks verified the default empty map, anonymous tokens, individual stat reveals, hidden and visible artwork, terrain filtering, and a moved token. Reviewed labels at a 390px viewport. The preview and download linked to the same PNG. The downloaded sample was 1260 × 1047 with only IHDR, IDAT, and IEND chunks.
- HTTP tests verified independent field classification, missing and unknown classifications, private artwork, artwork replacement, and stale preview rejection.
- Follow-up browser checks verified independent snapping, free dragging, circular terrain bounds, custom color, undo/redo, and persistence of both terrain and snap preferences on reload.
- Browser checks verified token drag, exact coordinate display, HP and altitude changes, undo/redo, map replacement without coordinate changes, grid scale, terrain elevation edits, and portrait upload and cropping.
- After stopping and restarting the editor, the browser reopened the moved token at its exact saved X/Y coordinates and displayed the saved map, terrain, scale and portrait crop. Automated HTTP tests also cover asset replacement, resizing, origin checks, and invalid artwork.
- A Windows artwork upload into a deeply nested temporary path exposed a temporary filename length issue. The atomic writer now uses a short temporary filename. Browser artwork checks were repeated successfully using the local workspace save.

## Next milestone

Plan the [connected bridge](docs/ACCEPTANCE_CRITERIA.md#m4-connected-bridge). Define the command allowlist, authentication, and DM approval boundaries. Verify restricted local commands before testing a round trip with ChatGPT.

Use Chat High for bridge access decisions and Work GPT-6.1 Sol High for implementation and verification. Follow the merge and backup policy in [README.md](README.md#development-policy).
