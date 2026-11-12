# ADR-0002: Authoritative state and logical X/Y/Z coordinates

**Status:** Approved architecture direction (subject to prototype validation)

## Context
Changing backgrounds, zooming or connecting an AI must never change the true tactical state.

## Decision
Store one versioned state independent of pixels; X/Y in logical squares, Z in feet relative to arena baseline, with terrain elevation separately tracked.

## Alternatives considered
Pixel positions and screenshot-based state rejected; pure 2D coordinates cannot model flight.

## Consequences and limits
Supports deterministic tests and vertical battles; exact movement/geometry semantics require targeted PF1E tests.
