# Development Handoff

**Checked:** November 11, 2026 (America/Chicago)  
**Repository:** https://github.com/MyStalker/fantasia-battleboard (private)  
**Foundation:** PRs [#1](https://github.com/MyStalker/fantasia-battleboard/pull/1) and [#2](https://github.com/MyStalker/fantasia-battleboard/pull/2) merged.  
**Milestone 1 branch:** `feat/encounter-state-engine`

## Current checkpoint

The Python state engine implements versioned encounter state, ground/terrain/air support with logical XY and absolute Z, explicit asset references, atomic revision-checked commands, previews, undo/redo, audit history, and atomic JSON persistence with recovery.

Use the [state engine guide](docs/STATE_ENGINE.md) for the Python API, validation rules, and local commands. The [acceptance criteria](docs/ACCEPTANCE_CRITERIA.md#m1-state-engine) are covered by the regression suite and synthetic fixture. Repository source and fixtures contain only generic sample data.

## Verified on Windows

- `py -3.10 -m unittest discover -s tests -v` passed all 25 tests on Python 3.10.11.
- `python -m unittest discover -s tests` passed all 25 tests on Python 3.15.2.
- Coverage includes invalid coordinates and IDs, atomic rejection, stale concurrent writers, state and history round trips, undo/redo, a terminated save process, failed replacement, and recovery from a corrupt or missing primary. An unsupported save version fails explicitly.

## Next milestone

Build the offline manual editor around the existing engine. Begin with a minimal localhost integration that opens an encounter, displays and moves a token, and reopens the saved encounter. Then add map backgrounds, portrait handling, and editing controls from [Milestone 2](docs/ACCEPTANCE_CRITERIA.md#m2-visual-editor). Player exports, remote ChatGPT access, and Pathfinder calculations remain later milestones. Power-loss behavior remains unverified.

Use Chat High for editor/API boundary decisions and Work GPT-6.1 Sol High for the first integration. Follow the merge and backup policy in [README.md](README.md#development-policy).
