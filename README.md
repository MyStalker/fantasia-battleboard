# Fantasia Battleboard

A local-first tactical battleboard for tabletop RPGs, initially Pathfinder 1e. Built for a Windows DM editor and portrait-based, player-safe PNG snapshots shared with a mobile player.

**Status:** Approved architecture, documentation foundation. Application and ChatGPT bridge are NOT implemented.

## Foundations
- Browser battlefield editor, configurable maps, portrait tokens, HP/AC, terrain, flight and altitude.
- Authoritative versioned encounter state, independent of rendering.
- DM/player projection separation: exports fail closed for unclassified information.
- Restricted authenticated command API for a future connected ChatGPT bridge.
- Offline manual operation without a connected AI.
- GitHub feature branches, acceptance criteria, ADRs, and verified handoff notes.

Start with [ARCHITECTURE.md](ARCHITECTURE.md), [ROADMAP.md](ROADMAP.md), and [docs/FEATURE_SPEC.md](docs/FEATURE_SPEC.md). See [HANDOFF.md](HANDOFF.md) for the verified development checkpoint.

## Repository separation
This repository holds application design and code, not Fantasia campaign canon or Mystaria bridge code. Do not commit private character art, spoilers, credentials, or encounter data to this **public** repository.

## Development policy
Keep main stable; perform substantive work on feature branches. Tests and review precede merges. No application installation command is provided yet because there is no application.
