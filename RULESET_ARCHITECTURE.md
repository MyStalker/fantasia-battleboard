# Battleboard 2.0 — ruleset architecture and Stage 1 foundation

See [audit](MYSTARIA_INTEGRATION.md) and [migration](SCHEMA_MIGRATION.md).
These are implementation boundaries, not new canon.

## Implemented Stage 1 contract (December 13, 2026)

- Schema 1 untagged saves continue through the same PF1e mechanics and retain
  schema 1 through read, write and history. They are never implicitly converted.
- Schema 2 requires an exact `ruleset: {id, version}`: PF1e
  `{"id":"pf1e","version":"legacy-1"}` or Mystaria
  `{"id":"mystaria","version":"hpd20-2026-12-12-c8"}`. Both have independent
  registry adapters in `battleboard/rulesets/`; ID/version is immutable in the
  engine. Unknown identities and mismatched history snapshots reject.
- The PF adapter delegates to existing tested movement/range/attack geometry;
  legacy imports and calculations are preserved. The Mystaria adapter is
  deliberately *manual-board only*. Its move command is a position correction
  with no PF distance, no movement expenditure. No PF AC/reach fields, timed
  condition automation, PF attack templates, attack resolution, or PF turn
  execution are allowed. Manual final Health, note/status labels, generic rolls
  and DM-supplied initiative scores/order are supported, not a native combat
  resolver. HP remains the shared stored ordinary-health field. Stage 3 adds optional
  independent resource snapshots and supplied native statistics without invented
  values; see [combatant resources](COMBATANT_RESOURCES.md).
- Browser **New encounter** defaults to Mystaria and creates an independent
  offline save; it never replaces the current encounter or attaches the existing
  bridge. Explicit CLI `--ruleset mystaria|pf1e` opens/creates a dedicated file;
  a mismatch on reopen rejects. Unscoped CLI creation stays PF1e for historical
  launcher compatibility, with an explicit tag on new blank saves.
- Tagged ruleset identity survives save, undo/redo, recap frames, bundle,
  token preset and tactical PNG recovery. Cross-ruleset token preset imports
  reject instead of silently transforming stats. A recovered/imported full
  encounter is independent and retains its own ruleset.
- Bridge reads advertise tagged board capabilities; legacy untagged read
  responses retain their old shape. Existing encounter UUID and key scope
  remain. Legacy PF attack and turn requests against Mystaria reject
  before any rolls or effects. Stage 2a replaces the blocked range operation
  with explicitly geometry-only measurement for Mystaria; never PF projectile
  range or a legal-reach ruling. The actual installed Slate/Portia service is
  unchanged until the user deploys updated source and separately verifies it.

Stage 2b adds explicitly committed, DM-adjudicated paid movement and independent displacement. See [MOVEMENT_SYSTEM.md](MOVEMENT_SYSTEM.md). No native attack resolver yet.

The subsequent sections describe planned extensions, not implemented gameplay.


## Three layers

- Shared engine: encounter lifecycle, canonical IDs, map geometry and occupancy,
  assets, generic resource/effect containers, event ledger, save/history,
  projection, rendering, revisions, authentication, validation and transactions.
- PF1e module: extract existing distance, reach, difficulty, attack resolution
  and initiative behavior without altering numeric or UI outputs. Preserve
  existing public commands and historical save behavior.
- Mystaria module: additive HP/d20 approved rules, typed resource routing,
  2-action turn budget, specific attack/defense and condition policies, rules-
  version-specific fixtures. Manual-only capabilities until sourced and tested.

Proposed Python package `battleboard/rulesets/` exposes a registry of immutable
ID/version/capabilities, a state validation adapter, legal-action/turn preview,
movement-cost/reach/targeting policy, resolve and start/end-turn functions.
Server selects adapter from encounter, not caller payload. JSON responses contain
rule ID/version and named breakdowns; JS surfaces fields based on capabilities.
Generic dice parsing and RNG stay separate from PF resolver. No switch on active
encounter and no implicit fallback for unknown versions. A new Mystaria campaign
defaults to Mystaria once released; legacy unscoped launch and PF campaign keep
PF default. Explicit creation selection always available.

## Data contract

Illustrative v2 additions: `ruleset: {id, version}`, stable campaign/encounter ID,
token `rules` payload for computed/known values and their provenance,
`resources` keyed by type + independent source ID, structured conditions,
temporary commitments and terrain/effect volumes. Null/omitted means unknown,
never invented zero. Distinguish effective attributes from raw stats/training and
equipment; don't recalculate an imported sheet until reviewed. Store
current/max as separate known values, resource visibility and recovery semantics.
Health, Shimmer (guard state dormant/active/broken, break timer, knockout counter),
personal MP, external/implement/enchanted-item MP remain disjoint. Per-character
persistent import references separate from encounter overrides, no silent writes
to external sheets. Preserve generic combatants and custom objects.

Stage 1 may introduce v1 compatibility resolver and registry before any v2
write; an inert Mystaria module must not present a playable ruleset until manual
controls and guarded dispatch exist. Ensure lower-version saves still round-trip
unchanged. Use specific command types for position correction vs paid movement,
resource changes, action commit/resolve/cancel/interrupt, preparation/trigger,
effect, turn advance and manual adjudication. No arbitrary remote state patch.
Server checks actor, turn, eligibility, revisions and relevant rules, validates
all changes then atomically saves. Seeded/injected rolls for tests; real rolls only
after authorization. Preview has no RNG consumption or persistent side effects.

## Shared geometry vs rules

Coordinates remain fractional XY grid squares, absolute Z feet, distinct physical
support and body height. Shared geometry gives distances, occupied volumes,
intersections and path candidates; rule adapters choose legal metric, thresholds,
and applicable movement costs. Do not copy PF's alternating diagonals into
Mystaria or silently adopt Lab's orthogonal experimental policy. See terrain
design for manual fallback.

## Source of truth and fixture approach

Start with portable JSON cases describing authoritative source revision, exact
section, explicit known inputs, expected results, rounding and applicability.
Both app and Lab can consume the same reviewed data (no Lab edits in this stage).
Use differential tests only when formulas and policy agree with source. Later
extract pure arithmetic functions into a versioned shared Python package if
integration overhead is lower than duplicate maintenance; no requirement to
install or connect the simulation worker just to play offline. Add no general
rules for unresolved cases, use explicit DM rulings with recorded source/scope.
