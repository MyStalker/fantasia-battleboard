# ADR-0005: Versioned JSON encounters, assets and reversible operations

**Status:** Approved architecture direction (subject to prototype validation)

## Context
Encounters must be portable, resilient and reproducible across sessions.

## Decision
Start with atomic versioned JSON state, stable asset IDs and separate portrait/background files; maintain undo and snapshots with schema migrations.

## Alternatives considered
Database-first persistence deferred until demonstrated need; storing large image blobs inside JSON rejected.

## Consequences and limits
Human-readable portable files; migration/versioning and crash tests required.
