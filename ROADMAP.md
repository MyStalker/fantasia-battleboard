# Roadmap

**Status notation:** Proposed → Approved → Implemented → Tested → Released.

| Milestone | Status | Main deliverables | Gate |
|---|---|---|---|
| 0. Foundation | Merged | Repository setup, architecture, ADRs, scope, handoff | Documentation review and verified branch/PR |
| 1. State engine | Implemented and tested | Versioned schema, validation, operations, JSON persistence, asset references | Unit tests for movement, rollback, revisions, serialization |
| 2. Manual editor | Implemented and tested | Map backgrounds, zoom/pan, portrait tokens, crop, drag, HP/AC/altitude | End-to-end UI + persistence checks |
| 3. PNG projection | Implemented and tested | DM/player visibility rules, player preview, sanitized PNG export | Negative secret-leak and image fidelity tests |
| 4. Connected bridge | Local and remote demo round trips verified | Restricted API, authentication, direct edits, undo history, remote connector | Verified local and remote ChatGPT round trips |
| 5. Tactics | Movement, range, reach, and burst templates implemented | Movement/range/reach/AoE, PF1e diagonals, 3D side view, initiative and durations | Pathfinder fixtures and edge-case tests |
| 6. Hardening | Windows startup and recovery checks in place | Undo/recovery refinement, usability, documentation, regression suite | Release checklist and rollback test |

## Recommended next development step

Tactical tools and [token and player-map polish](docs/MANUAL_EDITOR.md#share-a-player-map) are in place. Portable encounter bundles, PNG recovery, and direct file imports are implemented. The [Windows setup and release checks](docs/WINDOWS_RELEASE.md) cover startup, persistence, and rollback.

## Branch and merge policy

- `main` must remain usable; one purpose per branch.
- Implement on `feat/*`, fix on `fix/*`, documents on `docs/*`.
- Require documented acceptance criteria, applicable tests, review, and no known severe privacy regressions before merge.
- Prefer small commits; do not force-push published work.
- Merge only after deliberate review and a verified resulting commit SHA.
