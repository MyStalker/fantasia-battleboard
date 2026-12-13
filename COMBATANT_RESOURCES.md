# Mystaria combatant resources — Stage 3

This phase extends the existing local-first editor and tagged Mystaria v2
encounters. No new framework, database, character-sheet writebacks or live-save
migration. Pathfinder v1/v2 behavior remains unchanged. All new fields are
optional; old Mystaria tokens can open unchanged and show ordinary Health.
Choose a token and the **Combatant** tab (Mystaria only). Character objects
remain lightweight; blanks mean unknown, zero is a known value. The main map
and side view show independent red Health, gold Shimmer, blue personal mana,
and separately labeled equipment/other bars. Collapse unnecessary token bars
without deleting values. Existing Tokens → Sharing controls Health visibility;
each additional reserve defaults DM-only and has a separate player-visual flag.
These colors are UI choices, not Mystaria lore.

## Data and approved sources

Working rules revision: MyStalker/mystaria-codex
`bd5f666a7c9f2ded604dd5310fb0b9a823e50d46`, C8 (Dec 12);
start at `AGENTS.md` and `DM_Quickstart_Index.md`.
Source sections:

- `public/players/health.md`, Hero Shimmer Reserve, Falling and emergency
  rescue, Hero knockout and revival, Rest and medical care.
- `22_Combat_Endurance_and_Shimmer_Guard.md`, November 22 approved
  Shimmer Guard additive-HP rules and qualifying sleep correction, read with
  November 26 rebase/knockout/falling corrections and current C8 approval.
  Only the approved additive system is used, not historical wound/Power rules.
- `public/players/magic.md`, personal mana, Channel Limit, equipment and
  external mana; `35_Magical_Media_and_Contests.md` and
  `09_Equipment_and_Economy.md` November 26–27 soul-strain/commitment
  corrections. Store DM-supplied currently usable MP and capacities without
  inferring spell empowerment permission, race-specific reserves, personal
  capacity, Craft Mastery, or Channel Limit from an incomplete sheet.
- `22_Combat_Endurance_and_Shimmer_Guard.md`, November 27 unified
  Accuracy/Agility/Poise and December 12 C8; distinguish a supplied Accuracy
  bonus from actual physical, magical and technological Attack modifiers.

The old common `hp:{current,max}` field remains ordinary Health. Optional
`mystaria_stats` has numeric nullable effective attributes (STR DEX END INT
SKL), level, Accuracy bonus, actual Attack modifiers, Agility, Poise, armor,
AP, physical/magical damage, energy resistance, Movement proficiency/feet,
Channel Limit, Reflex and initiative modifier. Equipment defense and ability
notes are DM-only. Do not infer actual initiative score, trained Movement
ledger inputs, attacks, defenses, or spell statistics from these snapshots.

Optional `mystaria_resources` shape:

```json
{
  "qualifying_hero": null,
  "health_bar": true,
  "shimmer": {"current": null, "max": null, "state": null, "visibility": "dm", "show_bar": true},
  "personal_mana": {"current": null, "max": null, "visibility": "dm", "show_bar": true},
  "reserves": [],
  "break_hours_remaining": null,
  "knockout_count": null,
  "unconscious": null,
  "unconscious_hours_remaining": null
}
```

Each independent reserve has stable unique `id`, `label`, `kind`
(enchantment, implement, external_mana, other) and the pool fields current,
max, visibility, show_bar. The reserved system IDs are health, shimmer,
personal_mana. Up to 24 independent pools; known current and max must be
nonnegative, current cannot exceed known capacity. HP/Shimmer are whole
numbers. Manually supplied other resources can be fractional. Qualification
and guard state (unknown/dormant/active/broken/unavailable) are explicit.
A known qualifying Hero's Shimmer maximum must equal maximum ordinary Health.
Nonqualifying tokens cannot have a Hero reserve. A broken guard has zero
remaining reserve. These checks are validation, not derived sheet mechanics.

## Operations and narrow approved automation

- `set_mystaria_resources {token_id,resources,hp?,reason,dm_confirmed}`:
  replace native resource record and optionally ordinary Health atomically.
- `set_mystaria_stats {token_id,statistics,dm_confirmed}`: replace manual
  supplied effective statistics. Does not auto-recalculate other fields.
- `adjust_mystaria_resource {token_id,resource_id,delta,reason,dm_confirmed}`:
  adjust exactly one known pool; reject overflow, underflow and unknowns,
  rather than silently clamp, spill, regenerate or transfer. Stable IDs matter.
- `record_shimmer_break {token_id,post_mitigation_damage,reason,dm_confirmed}`:
  explicitly adjudicated single ordinary attack before HP deduction. For a
  known qualifying Hero with full intact dormant Shimmer, compute exact
  ceil(51 × combined maximum Health and Shimmer / 100). Example: synthetic
  310 + 310 capacity gives 317; 316 does not qualify. On valid Break negate
  the entire supplied HP damage, keep ordinary Health and knockout count,
  set reserve to zero/broken and 24 hours remaining. The event records the
  threshold, incoming and negated damage. Other effects are not resolved.

All four operations require confirmation and pass the same revisioned engine.
Remote edit_encounter additionally requires preview_digest tied to the exact
revision/request/operation batch. Preview shows before/after tokens and recent
resource events; no rolls and no change until confirmed. Retry identical
requests idempotently. Legacy direct Health edits remain manual and log a generic
Health edit; use native resource operations for meaningful DM reasons.

A bounded (128-event) `mystaria_resource_log` records resource changes,
before/after guard/KO fields and DM reason in saved state. Undo/redo restores the
snapshot/log. It is *not* the future append-only sequence/event cursor.
Full saves/bundles retain records and notes; existing tactical PNG recovery
retains resources and numeric stats but omits new free-text stat notes and the
resource event log. Existing export metadata filtering stays deferred (PR #50);
these PNGs are not sanitized and should remain DM-private.

## Deliberately manual / future work

Normal ordinary attacks first reduce ordinary HP, then active Shimmer protects.
No automated damage routing here: the activation-hit overflow edge needs a DM
ruling, and ordinary automatic recovery, status and falling Break exceptions,
knockout/awakening conditions, timers, sleep reset and strain/empowerment
interactions are Stage 4/5 or manual adjudications. Ordinary emergency Break
does not count as knockout; falling is different. A qualifying sleep fully
restores Shimmer and ends Break lockout; 24-hour-only refill is unresolved.
Manual state controls can record DM-confirmed changes without inventing a rule.
An exhausted Health value alone never auto-removes a token from initiative.

The native inspector is a working source prototype, not a full character
importer, action system or Windows deployment. Browser/Windows smoke and live
MCP adapter refresh remain separate release checks.

## Acceptance checks

Synthetic tests cover nullable values and signed stats, independent pools,
bounds and atomic rejection, qualifying/max constraints, threshold rounding,
Break versus active/unknown guards, non-incapacitating Break, DM confirmation,
player visual flags vs private notes, save/reload, bundle and tactical recovery,
undo/redo, stale revision, duplicate requests, encounter isolation, and
Pathfinder regression behavior. JS tests cover independent row/color/data
layout, unknown/zero values and visible player labels. No campaign data used.
