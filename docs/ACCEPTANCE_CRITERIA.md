# Acceptance Criteria by Milestone

**Status:** Pre-implementation specifications. Do not mark green without test evidence.

## M0 Foundation
Verified repo and feature branch; approved architecture and scope; ADRs, bridge policy, PF1E boundaries, handoff, and roadmap committed; foundation PR opened and reviewed; main only updated by approved merge.

## M1 State Engine
Versioned schema with validated coordinates and IDs; deterministic operations; atomic batch rejection; optimistic revision checks; JSON round-trip equality; migration/error behavior; undo/redo and crash recovery; test fixtures with ground, elevation and flight.

## M2 Visual Editor
Background replacement preserves positions; adjustable grid/arena; drag moves and numeric coordinate edits; portrait crop stays intact after reload; AC/HP labels readable; terrain layers and scaling; manual operation offline.

## M3 Player Export
Fail-closed projection before renderer; hidden enemy, name, portrait, HP, AC, private background and overlays excluded; same map positions in preview and PNG; exact output review; mobile readability tested.

## M4 Connected Bridge
Authenticated limited commands; no remote arbitrary commands/files; stale revision conflicts rejected; repeat calls idempotent; atomic batches; manual fallback; real ChatGPT-to-local end-to-end smoke test documented before declaring connected.

## M5 Tactical Rules
PF1e diagonal distances tested; footprints and reach tested; 3D positions, balcony/flight and side view tested; area template geometry and conditions/initiative tracked; house-rule choices documented.

## M6 Reliability
Snapshots, import/export bundles, path traversal and secret protection, performance under representative encounter sizes, crash/restart persistence, regression suite, installer/runbook and final review.

## Evidence policy
Every milestone report records commands, environment, observed outcomes, failures, known limits and verified commit/PR. Manual checks and simulated probes are distinct from automated and end-to-end tests.
