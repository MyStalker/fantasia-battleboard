# Battleboard 2.0 — Stage 0 technical audit

**2026-12-13 · proposed architecture, not a new game rules approval.**
Stalker owns mechanics and campaign decisions. Mystaria is the primary development
target; Pathfinder 1e remains a supported ruleset. This is an incremental change to
the existing Windows/local-first editor, not a new product or service.

## Audited snapshots

| Repository | Main commit examined |
| --- | --- |
| [Battleboard](https://github.com/MyStalker/fantasia-battleboard/tree/e5e547eb073c8220a0d4eb30b7a6245dc4e413c8) | `e5e547eb073c8220a0d4eb30b7a6245dc4e413c8` |
| [Codex](https://github.com/MyStalker/mystaria-codex/tree/bd5f666a7c9f2ded604dd5310fb0b9a823e50d46) | `bd5f666a7c9f2ded604dd5310fb0b9a823e50d46` |
| [Combat Lab](https://github.com/MyStalker/mystaria-combat-lab/tree/5d05c47ad49226bc5d1d738a229f72d48a9544be) | `5d05c47ad49226bc5d1d738a229f72d48a9544be` |
| [Fantasia campaign](https://github.com/MyStalker/fantasia-campaign/tree/cde2957fc4b329fc645dbd6ffd1cf40c0aedf781) | `cde2957fc4b329fc645dbd6ffd1cf40c0aedf781` |

Cloned all four main branches; reviewed README, architecture, roadmap, handoff,
feature spec, state engine, bridge protocol, acceptance criteria, PF1E rules and
current source. Codex AGENTS and DM Quickstart Index govern retrieval; latest
approved subject sections override older documents. Combat Lab AGENTS and
CANON_BOUNDARY identify research parameters, not live rules. Campaign
BATTLEBOARD_PROTOCOL owns verified handoff and confirmation cursors. No campaign
records were changed or included in fixtures. Repository metadata reports public
visibility despite older README descriptions; never commit private assets or
encounters, credentials, or tunnel configuration.

## Current application inventory and risks

| Area | Reuse | Gap or constraint |
| --- | --- | --- |
| Engine | `engine.py`, `operations.py`, `schema.py`, `storage.py`: validated snapshots, revisioned ordered commands, preview, atomic JSON writes, undo/redo | Strict v1 field sets; no ruleset discriminator. Undo (30) and history (100) bounded; migration must handle all snapshots, recap and receipts, not merely current state. |
| Editor | `editor.py`, `web/index.html`, `editor.js`, `board.js`, `renderer.js`: local HTTP, HTML/CSS/JS canvas, upload/crop, grid/drag/pan, tabs, side view | HP/AC labels and form payloads, ruler, effects and initiative assume PF1e. Resource/ability/action UI needs contextual capabilities. |
| Geometry | `range.py`, `tactics.py`, `web/ruler.js`, `reach.js`, `tactical-map.js`, `side-view.js`: fractional XY center, footprint, physical height, absolute Z, region elevations, paths and sight | PF alternating diagonal costs in Python AND JS; direct drag movement trace not validated pathfinder. Range/reach policy not universal geometry; wall/difficult/cover are coarse tactical flags. No water volume, movement mode or authoritative allowance. |
| Combat | `initiative.py`, `dice.py`, `dm_commands.py`, `recap.py`: generic dice, initiative order, timed condition/effect expiry, optional attack + HP change + advance in undoable batch | PF AC, threat ranges, crit multipliers, packet dice/resistance/DR; no Mystic resources, offensive action limit, status buildup, interrupted/prepared states. Preview of one turn does not validate full authorized sequence. |
| Persistence | `bundle.py`, `presets.py`, `png_backup.py`: portable imports, stable asset refs, distinct recovered encounter IDs | Bundle/preset/PNG snapshots do not substitute for whole session backup. Ruleset-tag every format, identify old PF records, review mixed token imports. |
| Bridge | `move_bridge.py`, `bridge_client.py`, `bridge_edits.py`, `remote_mcp.py`: separate authenticated opt-in listener, scoped encounter UUID, optimistic revision, idempotent receipts, direct edits | Separate Portia/Slate tool namespaces observed in current Mystaria Local Test tool descriptions. Slate resolve_attack/run_combat_turn still explicitly accept Pathfinder inputs. Don't route Mystaria through PF resolver. Some direct edits are trusted legacy operations; new approvals must be bound to actual plan and actor. Bounded history means receipts are not indefinitely deduplicated. |
| Export | `player_view.py` allowlists visible fields; `web/player.js`, `web/recap.js`, `export_player_png.cjs` render and export | **P0 privacy:** player-preview and player-recap endpoints append `tactical_backup(state)`, which contains DM-only tokens, stats, terrain, effects, initiative and HP history (notes/art excluded). Browser renderer embeds it in iTXt by default. Chat snapshot path explicitly passes backup:false; normal browser/CLI and recap exports are affected. Legacy shared PNGs must be treated as private; cannot recall past copies. Also review hidden-turn label, recap timing, visible art with secret markings, per-effect/resource visibility. |
| Continuity | `engine.history()`, independent `RollLog`, recap frames; Fantasia campaign protocol | History is a bounded list of operation names, not a complete mechanical ledger. Roll receipt has independent persistence. Need atomic event/roll/outcome/receipt data and stable cursors; undo emits compensating events, not deleted history. |

Current exposed MCP schemas were inspected, not the user's Windows process or live
encounter. No calls against live encounters, no tunnel restart, no configuration or
credential changes. The app's local MCP adapter is source-auditable; deployed
Mystaria Local Test wrapper is a separate integration boundary and must be verified
on a synthetic board in each namespace. No Combat Lab jobs submitted.

## Baseline evidence (unmodified main)

Linux scratch, Python 3.12.16 / Node 24.24.0:
- `python -m unittest discover -s tests -v`: 86 passed, 0 failures.
- `node --test tests/*.mjs`: 31 passed, 0 failures.
- Source review establishes privacy issue despite passing tests: existing tests
  explicitly expect the backup payload. Do not count the green suite as proof of
  privacy or Mystaria compatibility.
- No Windows release, live bridge smoke, real save migration, or full encounter
  playtest performed. Preserve Windows release checklist.

## Architecture decision and first implementation

Retain stdlib Python HTTP and JSON store, current JS canvas and no new database,
framework or multiplayer backend. See [ruleset architecture](RULESET_ARCHITECTURE.md),
[rules mapping](MYSTARIA_RULES_MAPPING.md), [terrain design](TERRAIN_SYSTEM.md),
[migration plan](SCHEMA_MIGRATION.md), [MCP plan](MYSTARIA_MCP_PROTOCOL.md).
Prefer a Python rules interface and shared golden fixtures over importing the
simulator wholesale. Lab current-HP spatial, encounter, environment and status
modules are useful reference candidates only; some policies are explicitly
experimental and older frozen HP modules use superseded numbers. Share reviewed
pure deterministic functions later if both repositories agree on release/version
and fixture ownership. Browser previews should call the same backend calculation
or use parity-tested, rule-versioned lightweight previews; never trust client
calculations for committed mechanics.

Safest first PR after this audit: separate player view/export from recovery PNG
metadata (including recap ZIP); retain legacy recovery and a distinctly labeled
DM-private recovery export. Test serialized projection and actual PNG chunks.
Zero save-format changes or game calculation changes. Then introduce PF-compatible
ruleset identity/dispatch and migration tests before enabling a Mystaria editor.
This order avoids layering new secrets onto the existing export leak.

## Proposed DM interface (review wireframe)

```text
┌ Battleboard 2.0 ─ Encounter / Mystaria (version) ─ Save · Undo · Player view ┐
│ Round 3 | Active: enemy A | Next: Hero | [Preview sequence] [DM approval]    │
├─────────────┬──────────────────────────────────────────┬──────────────────┤
│ Initiative  │ Map  /  Side  /  Layer selector           │ Selected token   │
│ portraits   │ [Select] [Move] [Target] [Terrain paint] │ Health   92/115  │
│ A · 2 acts  │                                          │ Shimmer  50/115  │
│ Hero · wait │  grass          shallow water ~ ~ ~      │ Mana      8/20   │
│ collapse ◀  │    N       ↗ path 25 ft                  │ 2 actions left   │
│             │            ⊕    ~  water z=0; bed z=-5  │ Move 25/30 ft    │
│             │                       ═══ platform +10  │ Quick | Full     │
│             │   ○ Hero          ○ enemy (air +15)     │ Prepare | Items  │
│             │                                          │ Stats | Statuses │
├─────────────┴──────────────────────────────────────────┴──────────────────┤
│ Expandable mechanical log: event · roll · modifiers · mitigation · result │
└────────────────────────────────────────────────────────────────────────────┘
```

Wireframe uses synthetic values only, not generated character statistics.
Board gets the majority of space; collapsible initiative, inspector and log;
small screens use one drawer at a time and a sticky turn/action line.
Resource bars independent (proposed red health, gold Shimmer UI, blue mana,
configurable; Shimmer's in-world purple is not changed). Use labels and values
in addition to color, unknown as “?”, per-resource visibility default private.
PF mode retains existing HP/AC controls and movement/rules; Mystaria has
no PF AC or PF action terminology. Keep player view and private recovery visually
and technically distinct. A reviewed interactive prototype is a later UI gate.

## Release gates

Stage-specific gates in [ROADMAP](ROADMAP.md); [acceptance criteria](docs/ACCEPTANCE_CRITERIA.md)
remain applicable. Add synthetic rule-versioned fixtures before any automated rule;
unknown values and unresolved mechanics yield explicit DM input, not zero or
a fallback to PF/legacy math. Manual mode remains usable. No auto-migration of
character sheets; no changes to shared canon or Combat Lab. Before release,
verify a complete synthetic encounter in each ruleset, privacy failures,
recovery/rollback, desktop offline use, and live authenticated bridge isolation.
