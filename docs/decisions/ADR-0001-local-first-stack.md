# ADR-0001: Local-first browser editor and optional Python backend

**Status:** Approved architecture direction (subject to prototype validation)

## Context
A single DM runs the editor on Windows, exports PNG to a mobile player and needs reliable offline operation.

## Decision
Adopt a local-first HTML/CSS/JavaScript editor with a Python HTTP backend where needed; keep network bound to localhost until secure integration is explicitly enabled.

## Alternatives considered
Electron/full VTT rejected as unnecessarily heavy; browser-only state storage is simpler but weak for controlled bridge integration.

## Consequences and limits
Lightweight and portable; requires explicit backend packaging and an authenticated bridge prototype.
