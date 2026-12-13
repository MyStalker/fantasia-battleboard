# Battleboard 2.0 — proposed ruleset architecture

See [audit](MYSTARIA_INTEGRATION.md) and [migration](SCHEMA_MIGRATION.md).
These are implementation boundaries, not new canon.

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
