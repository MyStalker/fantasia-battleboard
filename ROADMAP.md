# Roadmap

**Status notation:** Proposed → Approved → Implemented → Tested → Released.

| Milestone | Status | Main deliverables | Gate |
|---|---|---|---|
| 0. Foundation | Merged | Repository setup, architecture, ADRs, scope, handoff | Documentation review and verified branch/PR |
| 1. State engine | Implemented and tested | Versioned schema, validation, operations, JSON persistence, asset references | Unit tests for movement, rollback, revisions, serialization |
| 2. Manual editor | Approved goal, not implemented | Map backgrounds, zoom/pan, portrait tokens, crop, drag, HP/AC/altitude | End-to-end UI + persistence checks |
| 3. PNG projection | Approved goal, not implemented | DM/player visibility rules, player preview, sanitized PNG export | Negative secret-leak and image fidelity tests |
| 4. Connected bridge | Approved goal, not implemented | Restricted API, authentication, safe remote connector, batch updates, synchronization | Verified local AND actual ChatGPT round-trip tests |
| 5. Tactics | Approved goal, not implemented | Movement/range/reach/AoE, PF1e diagonals, 3D side view, initiative and durations | Pathfinder fixtures and edge-case tests |
| 6. Hardening | Approved goal, not implemented | Undo/recovery refinement, usability, documentation, regression suite | Release checklist and rollback test |

## Recommended next development step

Build the local manual editor against the [state engine](docs/STATE_ENGINE.md). Start with an offline load, move, save, and reopen flow, then add map backgrounds, portraits, and drag controls. Use Chat High for editor/API boundary decisions and Work High for the first integration.

## Branch and merge policy

- `main` must remain usable; one purpose per branch.
- Implement on `feat/*`, fix on `fix/*`, documents on `docs/*`.
- Require documented acceptance criteria, applicable tests, review, and no known severe privacy regressions before merge.
- Prefer small commits; do not force-push published work.
- Merge only after deliberate review and a verified resulting commit SHA.
