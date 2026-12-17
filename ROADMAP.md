# Roadmap

**Status notation:** Proposed → Approved → Implemented → Tested → Released.

| Milestone | Status | Main deliverables | Gate |
|---|---|---|---|
| 0. Foundation | Merged | Repository setup, architecture, ADRs, scope, handoff | Documentation review and verified branch/PR |
| 1. State engine | Implemented and tested | Versioned schema, validation, operations, JSON persistence, asset references | Unit tests for movement, rollback, revisions, serialization |
| 2. Manual editor | Implemented and tested | Map backgrounds, zoom/pan, portrait tokens, crop, drag, HP/AC/altitude | End-to-end UI + persistence checks |
| 3. PNG projection | Implemented and tested | DM/player visibility rules, player preview, sanitized PNG export | Negative secret-leak and image fidelity tests |
| 4. Connected bridge | Local and remote demo round trips verified | Restricted API, authentication, direct edits, undo history, remote connector | Verified local and remote ChatGPT round trips |
| 5. Tactics | Movement, range, reach, and burst templates implemented | Movement/range/reach/AoE, PF1e diagonals, 3D side view, initiative and durations | Pathfinder fixtures and edge-case tests |
| 6. Hardening | Windows startup and recovery checks in place | Undo/recovery refinement, usability, documentation, regression suite | Release checklist and rollback test |

## Battleboard 2.0 — current development queue

The milestones above retain their existing Pathfinder history. Mystaria is the
primary target for new development; PF1e remains fully supported. The
[Stage 0 audit](MYSTARIA_INTEGRATION.md) and [source map](MYSTARIA_RULES_MAPPING.md)
identify the baseline, source versions and gaps. The following stages extend,
not replace, the existing milestones.

| Stage | Status | Deliverable / acceptance gate |
| --- | --- | --- |
| 0 — technical audit | Audit complete; architecture proposed | Four pinned main snapshots, 86 Python + 31 JS baseline pass; architecture, migration, mockup, rule-source and MCP boundaries documented. |
| 0a — export privacy | Deferred by author; PR #50 open | Remove private data from ordinary player PNG and recap frames, maintain explicit private recovery route, verify raw chunks and recovery tests; legacy exported files stay private. |
| 1 — shared engine and rulesets | Foundation implemented and locally tested; Windows smoke pending | PF behavior unchanged; versioned registry, explicit creation ruleset, migration on copies with verified backup; unknown rulesets reject; round-trip legacy saves, undo, presets, imports and bridge. |
| 2a — terrain, water and geometric distances | Implemented and locally tested | Region categories and DM-entered properties, explicit water depth/surface/bed, token immersion support, layered geometric distance, known/unknown height. No gameplay cost inferred. |
| 2b — battlefield movement | Movement ledger implemented and locally tested | Explicit ordinary/Dash/Double Dash commitment, turn budget, path preview, DM-approved cost, retreat flag, forced/teleport modes, revisioned bridge, optional encounter rulings. Universal timing/metric, automated traversal/control and Windows smoke remain open. |
| 3 — combatant resources | Implemented and locally tested | Native Combatant panel, optional independent Health/Shimmer/personal and equipment pools, supplied effective stats, visible resource bars, approved emergency Break record, revision/undo/persistence. Normal routing/KO and export metadata privacy remain separate. |
| 4A — action economy and initiative | Implemented and locally tested | Shared two-action budget, one offensive commitment, Quick/Full modifiers, prepared-defense declaration, lifecycle/holds, native initiative d20 + Agility and safe boundaries. |
| 4B — direct combat | Implemented and locally tested | Single committed physical/energy/hybrid Quick or Full Attack, separate defense calculations and DM energy adjudication, combined critical and safe Health/Shimmer routing. |
| 4B — Pressure and control checks | Implemented and locally tested | Contextual Pressure and Reflex previews, grapple/trip/shove/disarm/pin checks, DM-approved effect and optional condition label. |
| 4B — status buildup | Implemented and locally tested | Effective ordinary-Health thresholds, default and adjudicated delivered buildup, separate clocks, reduction, badge projection and revisioned receipts. |
| 4B follow-on — named status effects | Initial effects implemented | Burning turn-end damage, Freeze and Binding restrictions, with explicit DM boundaries for open rules. |
| 5a — targeting geometry | Implemented and locally tested | Read-only DM path/volume previews, explicit smoke tiles and Smoke Sense, terrain contact and area candidates; no inferred legal attack or terrain defaults. |
| 5b — prepared defense triggers | Implemented and locally tested | Prior spent preparation linked to committed attack, persistent reaction hold, PC decision guard and DM-adjudicated result. |
| 5c — temporary battlefield zones | Implemented and locally tested | Separate movable volumes, configured obstruction/hazard notes, DM-set elapsed-round expiry, stored and shared geometry, target previews. |
| 5d — terrain tile editing | Implemented and locally tested | Named paint layers, brush stroke, rectangular fill and erase with preview; stable aligned cell IDs, unrelated region preservation and undo. |
| 5e — falling damage and Hero HP knockout | Implemented and locally tested | Effective uncontrolled fall, capped/water-adjusted damage, fall-specific rescue/HP knockout, DM-confirmed ordinary defeat, healing/wake and rest count reset, protected action/reaction boundaries. |
| 5f — environmental impacts and Buried | Implemented and locally tested | Aimed individual and single-check-per-victim area impacts, DM natural hazard DC/raw impact, approved velocity and actual cover/escape, persistent managed Burial with action-budget struggle/rescue, actual material clearance and guarded status Break. |
| 5g — layered traversal and water previews | Implemented and locally tested | Swept rectangular footprints vs box/circle volumes, water start/end and fluid-path distance, body/zone contacts, configured restrictions, opt-in layered walking costs with manual override. |
| 5h — fire, ash and media | Implemented and locally tested | Managed five-foot fire/ash/water/ice/steam/smoke tiles and reviewed material conversion, cooling and round production; 2× ash traversal, once-per-victim-turn eligible Burning exposure, separate dousing. |
| 5i — Erosion, Lightning and Sonic | Implemented and locally tested | ER reference, atomic transfer, reviewed Lightning three-turn trigger/action forfeiture, Sonic Pressure/sensor threshold/Stun/Deafened and actual healing, shared ledger and manual reconciliation. |
| 5j — Toxicity, Hex and psychic status exceptions | Implemented and locally tested | Dynamic Toxicity/residue/Afterglow with reviewed bypass damage, acute Hex stages/one medical crisis roll/separate burden and actual reserves, mental 1×/4× accumulation/release/actual durations, Sleep and reviewed counters. Unfinished poisons and exact rates remain manual. |
| 5k — remaining advanced effects | Deferred pending specific canon / release needs | Ability-specific targeting, control, Air, poison/Hex rates and other unresolved mechanics remain DM adjudicated; prioritize usable AI integration and release verification. |
| 6a — deterministic NPC sequence | Implemented and locally tested | Authenticated exact-revision preview/digest; ordered explicit NPC steps, one approved atomic prefix, verified player decision and reaction-hold boundaries, idempotency and rollback. |
| 6b — private event journal and handoff | Implemented and locally tested | Atomic committed-revision journal, explicit retained coverage/gaps, compensating undo/redo, confirmed local handoff with chained cursor and digest. |
| 6c — conditional/resumable NPC plans | Implemented and locally tested | Explicit bounded predicates/fallbacks; deterministic valid prefix and checkpoint committed atomically, reaction/PC/revision pauses, exact retry, fresh reviewed resume, consolidated journal and local handoff. |
| 6d-a — campaign-bound archive and publication package | Implemented and locally tested | Immutable confirmed mechanical archive, explicit Slate/Lillia + encounter + dedicated private repo binding, create-only Markdown package, client read-back receipt, offline manual export and synthetic fixture; existing campaign repositories are public and not valid raw-log targets. |
| 6d-b — hosted release and real campaign publication | Tunnel restored; native deployment/Windows smoke and private destination pending | Dec 16 read-only Portia/Slate transport verified; Slate still returned legacy v1 and native Mystaria tools were absent from the plugin catalog. Deploy current adapter, verify tagged disposable v2 fixture and native tools, complete Windows/hosted smoke, then select and verify an approved private Slate handoff repo before real publication. Public campaign canon remains separate. |
| 7a — reviewed character import | Implemented and locally tested | Current-rule snapshot adapter, independent source/token ID, private preview/import, unknowns and independent reserves, no source overwrite or old-mechanics conversion. |
| 7b-a — reviewed character field reconciliation | Implemented and locally tested | Collapsible source comparison, exact selected profile fields and existing resource maxima/labels, reviewed source revision/digest receipt, current resources and combat state preserved, no legacy conversions. |
| 7b-b — map-first responsive workspace | Implemented and locally tested | Collapsible independent docks and map focus/restore, stacked medium viewport dock, global combatant picker and private native summaries, grouped navigation and compact menus, actual turn/action ribbon, app-wide feedback. All original controls preserved; Windows visual smoke still pending. |
| 7c-a — private log and local handoff UI | Implemented and locally tested | Revision-paged ordered journal, grouped summaries and exact receipts, explicit coverage gaps and verified baseline, local handoff status/exact preview/confirm/archive read, compact DM copy and full private JSON download; recovered editor scope and no board mutation/publication. |
| 7c-b — workflow/performance and release checks | Source performance implemented and locally tested; operator smoke pending | [Disposable larger encounter workload](PERFORMANCE_READINESS.md), compact compatible saves, narrow receipt lookup, 96-turn attack and recovery verification. Windows offline/hosted smoke, private publication destination verification, and rendered usability remain pending. |
| 7d — character integration follow-up | Pending approved current data format | Direct adapter when an approved current HP/d20 sheet format exists, structured equipment/abilities; existing reviewed manual/snapshot editor remains usable. |

Every phase must deliver usable manual operation, independently testable changes,
no speculative mechanics, no live save mutation for tests, and a reviewed PR
with fixed backup branches. The author deferred Stage 0a so development can proceed without changing
player export filtering. PR #50 remains separate, not deployed. Stage 1 uses
an explicit manual-board mode with Pathfinder calculations disabled; mechanics
are implemented in subsequent stages. Legacy v1 stays exactly PF1e; new v2
records have immutable ruleset identity. No live save migration. See
[RULESET_ARCHITECTURE.md](RULESET_ARCHITECTURE.md).

## Branch and merge policy

- `main` must remain usable; one purpose per branch.
- Implement on `feat/*`, fix on `fix/*`, documents on `docs/*`.
- Require documented acceptance criteria, applicable tests, review, and no known severe privacy regressions before merge.
- Prefer small commits; do not force-push published work.
- Merge only after deliberate review and a verified resulting commit SHA.
