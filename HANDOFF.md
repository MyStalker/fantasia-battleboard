# Development Handoff

**Checked:** November 11, 2026 (America/Chicago)  
**Repository:** https://github.com/MyStalker/fantasia-battleboard (private)  
**Foundation:** PRs [#1](https://github.com/MyStalker/fantasia-battleboard/pull/1) and [#2](https://github.com/MyStalker/fantasia-battleboard/pull/2) merged.  
**State engine:** PR [#3](https://github.com/MyStalker/fantasia-battleboard/pull/3) merged.  
**Manual editor:** PR [#4](https://github.com/MyStalker/fantasia-battleboard/pull/4) merged.  
**Manual editor follow-ups:** PRs [#5](https://github.com/MyStalker/fantasia-battleboard/pull/5) and [#6](https://github.com/MyStalker/fantasia-battleboard/pull/6) merged.  
**Player export:** PRs [#7](https://github.com/MyStalker/fantasia-battleboard/pull/7) and [#8](https://github.com/MyStalker/fantasia-battleboard/pull/8) merged.  
**Local move bridge branch:** `feat/local-move-bridge`

## Current checkpoint

The offline editor runs on localhost and drives the revisioned Python encounter engine. The opt-in move listener lets ChatGPT Work read token positions and queue a horizontal move. The DM reviews it in the editor. The player preview and download use the same PNG from the allowlisted player snapshot.

Use the [manual editor guide](docs/MANUAL_EDITOR.md) for launch and file handling. The [state engine guide](docs/STATE_ENGINE.md) documents the engine commands and recovery.

## Verified on Windows

- `py -3.10 -m unittest discover -s tests` and `python -m unittest discover -s tests` passed all 42 tests on Python 3.10.11 and 3.15.2. The updated browser module passed the Node syntax check.
- ChatGPT Work used `battleboard.bridge_client` to read a synthetic encounter at revision 0 and propose Scout's move from (5.5, 6.5) to (7.5, 6.5). Approval in the browser applied the move at revision 1. A repeated proposal returned the same receipt and the saved state and audit event matched the result.
- HTTP tests verified distinct listener routes and credentials, disabled-by-default startup, field rejection, expired and stale proposals, concurrent approval, undo, and applied receipt recovery.
- Browser checks verified the default empty map, anonymous tokens, individual stat reveals, hidden and visible artwork, terrain filtering, and a moved token. Reviewed labels at a 390px viewport. The preview and download linked to the same PNG. The downloaded sample was 1260 × 1047 with only IHDR, IDAT, and IEND chunks.
- HTTP tests verified independent field classification, missing and unknown classifications, private artwork, artwork replacement, and stale preview rejection.
- Follow-up browser checks verified independent snapping, free dragging, circular terrain bounds, custom color, undo/redo, and persistence of both terrain and snap preferences on reload.
- Browser checks verified token drag, exact coordinate display, HP and altitude changes, undo/redo, map replacement without coordinate changes, grid scale, terrain elevation edits, and portrait upload and cropping.
- After stopping and restarting the editor, the browser reopened the moved token at its exact saved X/Y coordinates and displayed the saved map, terrain, scale and portrait crop. Automated HTTP tests also cover asset replacement, resizing, origin checks, and invalid artwork.
- A Windows artwork upload into a deeply nested temporary path exposed a temporary filename length issue. The atomic writer now uses a short temporary filename. Browser artwork checks were repeated successfully using the local workspace save.

## Next milestone

The [local move bridge](docs/BRIDGE_PROTOCOL.md#use-the-local-move-bridge) is usable from ChatGPT Work. The remote custom MCP connection and batch moves remain pending for [Milestone 4](docs/ACCEPTANCE_CRITERIA.md#m4-connected-bridge).

Use Chat High for bridge access decisions and Work GPT-6.1 Sol High for implementation and verification. Follow the merge and backup policy in [README.md](README.md#development-policy).
