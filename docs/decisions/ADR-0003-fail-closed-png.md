# ADR-0003: Fail-closed player projection for PNG export

**Status:** Approved architecture direction (subject to prototype validation)

## Context
DM may have secret enemies, locations, artwork and stat fields in their editor.

## Decision
Build a separate explicit player-safe state projection before rendering. Unknown permissions default hidden. Preview and exported PNG derive from that projection.

## Alternatives considered
Hiding objects visually and exporting the DM canvas rejected: can leak invisible layers, metadata, or secret background art.

## Consequences and limits
More data-model work, but strong default protection and testable privacy boundaries.
