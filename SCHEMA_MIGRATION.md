# Proposed safe schema migration

No live schema migration has been performed. Stage 1 adds transparent v1
compatibility and typed v2 creation, plus
`battleboard.migration.prepare_pf1e_v2_copy(session)`: an I/O-free validated
candidate conversion for legacy PF1e. It copies rather than mutates its input,
tags current, undo, redo and recap snapshots, and preserves history, IDs,
resources, revisions and cursors. Tests use a disposable verified original
file copy; production file migration (including assets, .bak and roll logs)
is not exposed or run. Old saves need no conversion to remain playable.
Existing version 1 encounters
and all snapshot formats are PF-compatible by historical identity; never
reclassify existing Slate boards as Mystaria automatically.

1. Inventory all persisted shapes: primary session, sibling .bak, undo/redo,
   recap snapshots/cursors, bounded audit and bridge receipts, roll log, assets,
   encounter/token presets, bundles and historical PNG tactical recovery
   metadata, launcher scopes and configuration. Record schema version separately
   from ruleset version. Unknown formats fail closed and stay untouched.
2. Introduce read-only adapter for v1 (implicit PF1e) and preserve exact v1
   write/validation path while tests characterize legacy behavior. Register PF
   and Mystaria rulesets; create new typed encounters only once supported.
3. For explicit conversion, stop edits to target save; make a timestamped
   verified copy of complete session + .bak/asset/preset/roll/log dependencies
   outside source control. Validate original, hash every file, test opening a
   copy using existing version. No in-place overwrite before backup verification.
   Stage migration into a distinct candidate path, convert all snapshots under
   same encounter ID/revision mapping, preserve history/cursors and assets;
   never rewrite existing PF mechanical values or delete unsupported fields.
4. Validate entire migrated document, compare stable IDs, asset hashes,
   stats, initiative, raw positions, undo/redo/recaps, request replay status.
   Test unsupported versions, corrupted input, stale save conflicts and
   failure mid-write; atomically publish only reviewed successful candidate.
   If it fails, retain source and backup untouched; fix on new copy.
5. Token preset import across rulesets requires explicit review/field mapping;
   unknown data stays unknown. Recovered old PNGs/bundles open independently,
   retain PF identity unless their stored version proves otherwise. No active
   encounter ruleset switching. Historical sheets not auto-migrated.
6. Rollback: stop new writer, restore archived session and its asset/log pair
   (not just JSON), verify hashes, open with previous app version. Preserve
   later data separately for adjudication, not silently replay incompatible
   revisions. Test Windows locking and restart on disposable data.
