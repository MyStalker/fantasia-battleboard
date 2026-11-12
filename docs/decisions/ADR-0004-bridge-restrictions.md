# ADR-0004: Restricted authenticated command bridge

**Status:** Approved architecture direction (subject to prototype validation)

## Context
AI-guided movement is useful but must not grant arbitrary local access or decide player actions.

## Decision
Use schema-validated allow-listed commands, stable IDs, optimistic revisions, authenticated transport, atomic batches, previews, undo and audit logs.

## Alternatives considered
Mouse automation and unrestricted local shell/filesystem exposure rejected.

## Consequences and limits
Requires connectivity validation and permissions design; manual editor remains independent.
