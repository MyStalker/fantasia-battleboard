# Changelog

## Unreleased — Burning, Freeze and Binding

- Preview and apply approved Burning ticks at the native proper turn boundary. Pause uncertain routing or cadence.
- Track the actual Binding location, active Freeze/Binding movement constraints and incapacitation, with contextual Pressure for DM review.

## Unreleased — Mystaria status tracks

- Track delivered buildup, threshold severity, eligibility, sources and independent buildup/active clocks. Record ordinary ally counters or DM-defined removals.
- Preserve private preview receipts and optional shared active badges. Named exceptions use DM thresholds, clocks and effects.

## Unreleased — Mystaria Pressure and control maneuvers

- Preview contextual net Pressure, Evasion, Reflex and Trapped on direct checks.
- Preview one committed grapple, trip, shove, disarm or pin against the higher of adjusted Agility and Poise. Record the confirmed outcome and optional condition label on success.

## Unreleased — Mystaria energy and hybrid direct attacks

- Separate physical armor/AP and DM-adjudicated energy results in one direct attack. Apply critical and Shimmer routing to the combined post-defense damage.
- Pause landed hits with unresolved energy defense and retain the ruling in the private attack receipt.

## Unreleased — Mystaria direct physical attacks

- Preview and apply one committed Quick/Full attack, including confirmation and post-armor critical damage.
- Apply adjudicated ordinary damage and approved Shimmer routing in the same revision as attack resolution. Pause for overflow, unknown resources, or a knockout ruling.

## Unreleased — Mystaria action economy

- Shared movement and action budget, one offensive commitment, Quick/Full previews and explicit proposed/committed/interrupted/resolved/cancelled steps.
- Native initiative roll recording, verified in-order advancement, player-decision and reaction holds, and revision-bound remote review. Ordinary attacks still resolve manually.

## Unreleased — Mystaria combatant resources

- Native Combatant tab, known/unknown attributes, Health/Shimmer/personal Mana and independent named reserves. Red/gold/blue bars and per-pool visual flags.
- Confirmed revisioned manual resource edits, bounded event snapshots, and approved ordinary-hit emergency Shimmer Break adjudication. No automatic normal damage routing, recovery or character-sheet writes.
- Full persistence, undo/recovery and authenticated edit preview; PF regression retained. Existing recovery PNG metadata remains private.

## Unreleased — Mystaria movement commitments

- Explicitly commit ordinary/Dash/Double Dash allowance, track spent feet and other actions, preview paths and confirm DM-approved cost. Default unresolved timing/manual costs; optional recorded local ruling.
- Distinct correction, paid, forced/teleport movement; turn revisit, revision, undo, recovery and authenticated bridge protections. Geometry and possible terrain contacts are not automatic path legality.

## Unreleased — Mystaria terrain, water and physical geometry

- Native visual terrain categories, DM-defined movement/visibility/cover/hazard properties, surface/bed depth, immersion support and side-view water volumes.
- Geometric distance preview and scoped bridge measurement; body gap/overlap unknown when height is absent. No reach ruling, movement expenditure or new combat mechanics.

## Unreleased — Ruleset foundation

- New explicitly tagged Pathfinder/Mystaria encounter types, independent new encounter creation and dedicated Mystaria launcher.
- Original v1 Pathfinder state and mechanics remain compatible. Mystaria manual boards reject Pathfinder automation; resource and tactical rule work follows.
- Metadata-only migration candidate preparation preserves old history; no automatic live migration.

## Unreleased - Reusable scenes and effect previews

- Browse, export and import named token and encounter presets with artwork.
- Preview and clear hypothetical bursts from ChatGPT without changing saved state.

## Unreleased - Tactical PNG recovery

- Embed a tactical save in every exported PNG, including recap frames, and recover it as a separate encounter.

## Unreleased - Combat recap exports

- Save turn snapshots independently of undo and export player-facing PNG sequences for one round or the entire combat.
- Support turn and round ZIP exports from Player preview, the local bridge CLI, and the remote MCP server.

## Unreleased - Side-view exports and player-round HP

- Export the side view and choose turn-by-turn or player-round HP. Added a Windows launcher for the dedicated editor.

## Unreleased - Live movement and health changes

- Show movement cost while dragging and translucent health changes on DM maps and player PNGs.

## Unreleased - Token and player-map polish

- Added private token notes and health bars. Player PNGs show separately tracked HP gains and losses for the current turn, plus optional cropping, a legend, and explicitly shared spell templates.

## Unreleased - Tactical tools

- Added directional cone and line templates, terrain types, sight and cover previews, difficult terrain movement accounting, and saved movement trails and recaps.

## Unreleased - Condition badges

- Added ten monochrome condition icons with optional countdowns, editable names, and visibility-filtered player PNG badges.

## Unreleased - Conditions and durations

- Track ongoing and timed token conditions and burst effects. Initiative round transitions advance timers, and reversing a round restores expired entries.

## Unreleased - Projectile range

- Range labels the 3D projectile distance between tokens and centers it in the footer. The bridge exposes the same measurement through a read-only tool.

## Unreleased - Initiative and PNG readability

- Initiative opens alongside the board and shows approved token portraits. Player PNGs include those portraits and place compact stat labels around nearby tokens.

## Unreleased - Initiative tracker

- Added an editable turn order, round counter, and current-turn marker. Player PNGs include the visibility-filtered tracker.

## Unreleased - Side view editing

- Added physical token height, side-view token and burst placement and dragging, and live reach and burst highlights based on token volume.

## Unreleased - Side view

- Added a battlefield elevation view with token support and height above local ground, plus an optional encounter-specific side map with elevation alignment.

## Unreleased - Spherical bursts

- Added a Sphere option with an editable center elevation, a center-plane preview, and token highlights that account for altitude.

## Unreleased - Altitude-aware melee reach

- Hovering over a character outlines tokens within 3D reach. The grid overlay shows reach at the source's elevation, or at the target's elevation when using Range.

## Unreleased - Altitude-aware range

- Range reports horizontal distance, signed elevation difference, and 3D grid distance. The token list can pick either endpoint when portraits overlap.

## Unreleased - Out-of-combat tokens

- Added a red X for out-of-combat tokens, with a toggle in the editor and ChatGPT bridge. Marking the active token clears its turn.

## Unreleased - Burst effects

- Added saved burst templates with live previews, editable radii, and red highlights for overlapping tokens. Each burst has its own highlight toggle, on by default.

## Unreleased - Token range and reach

- Hover over a character to see its melee reach, configurable up to 50 feet.
- Measure range between the nearest occupied squares of two tokens.

## Unreleased - PF1e movement ruler

- Added a grid ruler with distances in feet, movement squares, and waypoints. Successive diagonals alternate their cost across the entire route.
- Added movement fixtures for mixed paths, retracing, custom scale, and grid placement under pan and zoom.

## Unreleased - Object name visibility

- Added a per-object name toggle for the DM map and player PNG, available in the editor and both ChatGPT bridges.

## Unreleased - Object tokens and circle placement

- Added rectangular Object tokens with stats hidden in the DM editor, ChatGPT bridge views, and player PNG. Characters keep round portraits by default.
- Added direct object placement and token type changes to the remote MCP plugin.
- Added separate terrain buttons for creating rectangles and circles. Circles resize by diameter.

## Unreleased - Direct bridge edits and undo history

- Apply authenticated bridge edits in one save and return an applied receipt. Remote ChatGPT uses `apply_move` for immediate moves.
- Added Undo history to roll back several saved changes at once, with single-step Undo and Redo retained.

## Unreleased - Local token bridge

- Added token creation, renaming, deletion, stat and altitude changes, footprint changes, portrait staging, and visibility edits to local bridge proposals.
- Added before-and-after proposal review and an Accept all proposals action that saves compatible proposals as one undoable edit.

## Local move bridge

- Added an opt-in localhost listener for reading token positions and proposing one horizontal move.
- Added DM review in the editor, revision checks, duplicate request handling, and applied move receipts.

## Player preview and export

- Enabled player visibility by default for new editor items and token details. Artwork replacements honor the prior visibility choice.

- Added explicit player visibility for tokens, individual token details, terrain, and the background.
- Added a filtered player snapshot and a shared renderer. The preview displays the same PNG offered for download.
- Added Ctrl+Z and Ctrl+X shortcuts for board history outside editable fields.

## Offline manual editor

- Added independent token and region snap toggles, draggable terrain, circular regions, and custom region colors.

- Added a localhost browser editor and sample encounter with autosave, undo, and redo.
- Added draggable tokens and editing for positions, altitude, footprint, HP, AC, arena dimensions, grid scale, and terrain elevations.
- Added local map and portrait uploads and non-destructive portrait cropping.

## Encounter state engine

- Added the version 1 encounter schema, stable token and asset IDs, logical XY coordinates, absolute altitude, and terrain elevation.
- Added revision-checked command batches, non-mutating previews, undo/redo, and bounded history.
- Added atomic JSON saves, previous-save backup, and explicit recovery for missing or corrupt primary saves.
- Added a synthetic encounter fixture and regression tests for the Milestone 1 acceptance criteria.

## Documentation foundation — November 11, 2026

- Recorded the approved Battleboard architecture, ADRs, roadmap, bridge contract, and PF1E rules boundaries.
- Established verified GitHub merges and fixed backup branches.
