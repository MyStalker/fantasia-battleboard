# Stage 5h — managed Mystaria fire, ash and environmental media

## Approved source mapping

Current main of MyStalker/mystaria-codex pinned
`bd5f666a7c9f2ded604dd5310fb0b9a823e50d46`, current additive HP/d20:
- `35_Magical_Media_and_Contests.md`, November 19 “Ash left by extinguished
  fire”: one ash tile per extinguished fire tile, twofold terrain movement,
  Hot Ash age <60 seconds, Cold Ash at 60 seconds, half comparable Burning
  buildup from Hot Ash; qualifying Pyromancy heat absorption immediately cools.
- Same file November 22 “PUDDLE-FIRE EXTINCTION, BURNING DOWNGRADE RESET,
  SHIMMER ABSORPTION” and “BURNING ROUNDING, FIRST TICK AND EXCLUSIVE TERRAIN
  STATES”: one actual qualifying puddle extinguishes one five-foot fire tile
  (water → steam, fire → Cold Ash); ice → water, fire → Cold Ash, no automatic
  second reaction; fire and Hot Ash/water/ice are exclusive on the same
  physical surface. Fire and legally compatible Hex/threads coexist; no
  automatic clearing of Hex/threads or creature Burning. Eligible spell fire
  1× source offensive Spell Power, Hot Ash 0.5×, once per affected status per
  creature turn, not per crossed tile. Steam has no approved universal harm or
  obscuration. Existing named Burning tick, Shimmer and status mechanics remain.
- Same file unified status framework “Burning” physical dousing exception and
  current `public/players/conditions.md`: sufficient lawful physical dousing
  fully clears actual creature Burning (separate from extinguishing terrain).
- `22_Combat_Endurance_and_Shimmer_Guard.md`, November 18 “Environmental fire
  spread, smoke production and basic ignition”: at beginning of round, genuine
  fire spreads at 25% into real fuel along actual wind/route, one smoke tile per
  active fire tile per round. Rounding, exact edge ignition d4 result, basic
  harm, smoke lifetime, ventilation and ordering are open. November 22 current
  HP/d20 conversion and current tile smoke rules remain applicable.
No old wound/SPD rules, pre-conversion damage or Combat Lab experiment used.

## Editor and data

**Fire / Ash** panel creates actual managed five-foot tiles in existing terrain,
distinct from generic map regions and temporary spell zones. Stable IDs,
absolute surface elevation, independent DM/player visibility and phase colors.
Fire, Hot Ash, Cold Ash, puddle, ice, water, steam and smoke. Managed records
cannot be directly edited, moved, erased or replaced by generic terrain/zone
operations; explicit correction/removal and visibility controls. At identical
XY/surface height, incompatible managed fire/hot ash/water/ice combinations
reject; generic DM terrain still requires actual geometry adjudication, and
Hex/threads on their independent zones are not deleted. Cold ash plus water or
steam are separate layers. No assumed liquid depth or steam volume. Smoke units
may overlap spatially without multiplying the number of smoke-filled tiles on
a sightline. Use already approved explicit smoke tile preview.

Record eligible *actual* source offensive Spell Power (nullable unknown/natural).
Dry extinguish leaves Hot Ash age zero; wet or ice contact consumes the exact
recorded counter ID and moves that material to the confirmed contact tile,
converting both records atomically. A puddle previously spent as steam cannot
be spent again; meltwater volume/eligibility needs separate DM review. No fire
conversion alters existing creature status. Heat absorption cools selected
actual Hot Ash after lawful action/resource/medium review, not a new free spell.
No ash reheating, automatic ash extraction, heat-to-mana conversion or guessed
material quantity.

**Age** applies confirmed elapsed in-world seconds to all current Hot Ash
clocks, with exact 60-second boundary. Not wall-clock time; no invented
seconds-per-round conversion. **Round fire production** explicitly reviewed once
per numbered round (actual start-of-round timing, not automatic turn advance).
Supply new genuine fuel placements, at most 25% of pre-spread fire count
(DM-confirmed down/up for fractional counts; exact for multiples of four);
supply actual smoke placement units, one per fire tile under DM-confirmed
phase ordering (starting fire or including newly spread). New spread is
ordinary environmental fire, not a repeated original spell attack; unknown
offensive source Power. No inferred fuel, wind, reaction, d4 ignition or
damage, smoke survival/dispersion, automatic attack or area spell.

**Exposure** selects one actual eligible fire/Hot Ash tile, confirms source
Power and victim's current proper turn. Applies actual 1×/0.5× buildup through
the existing default status resolver; same victim/round cannot receive a second
terrain Burning exposure even from a different tile, after dousing, or when
revisiting a turn. On a newly qualified active track use named Burning with
unresolved tick phase (DM sets phase in Statuses); prior active timing stays
with existing named-status logic. Actual exposure during a different actor's
turn, unknown or natural fire Power, prior custom Burning thresholds, contact/
conversion order and choice among multiple overlapping sources require explicit
manual adjudication; do not use generic status adjustment to duplicate a
confirmed exposure. Douse clears both buildup and active effect/clock only
after an actual sufficient lawful counter was performed. This is recording a
reviewed consequence; existing action/resource accounting is separate,
including player choices. No virtual material, extra actions or spell powers.

Both ash phases supply exactly ×2 configured movement cost at actual mapped
surface under opt-in layered Euclidean table ruling. Hot Ash still reports
separate exposure review, no automatic status from moving across it; manual
cost remains available. Airborne path above actual ash surface does not contact
it. No other terrain category gains automatic consequences.

## Authenticated integration and persistence

`edit_encounter` exact revision, preview_digest, explicit approval:
`update_mystaria_medium {method,inputs,reason}`. Existing engine validates
all commands atomically; same request UUID retries idempotently. Methods:
- record `{tiles:[{id,x,y,elevation_ft,phase,source_power,ash_age_seconds,visibility}]}`
  (power only fire/Hot Ash; age only Hot Ash, <60; null otherwise).
- extinguish `{fire_id,method:dry|puddle|ice,counter_id:null|id}`.
- cool `{tile_ids}`; age `{seconds}`.
- round_fire `{new_fire_tiles:[{id,x,y,elevation_ft,visibility}],smoke_tiles:[same],spread_rounding:down|up|exact,smoke_basis:starting_fire|including_new_fire}`.
- expose `{token_id,tile_id,visibility}`; douse `{token_id}`.
- remove `{tile_ids,positional_correction:boolean}`; visibility `{tile_ids,visibility}`.
`changes.medium_events`, terrain/token/status changes and ordered journal
retain receipts. Full JSON/bundle and undo preserve material states and
per-combat exposure/production keys. Keys reset on deliberate new combat,
not round navigation. Old saves load unchanged; updated app needed for new
optional records. Player visual projection includes only explicitly visible
phase/color, no private source Power. Legacy PNG metadata recovery retains
material phases/ages and numerical dedupe keys but deliberately drops new
source Power (must reconcile it from full DM save); previous author-deferred
general privacy PR #50 is unchanged. Full private saves retain all source
values and records. No live encounter/canon/sheet writes.

## Remaining

Off-turn and overlapping source exposure ordering, generic natural ignition/
damage, fuel automation, exact ash reheat/cost and smoke lifetime, Hex damage/
drain rates and further material-specific status exceptions remain DM reviewed
pending approved rules. Windows/offline visual and live tunnel/MCP smoke
pending.

Verification: 219 Python and 57 Node tests pass, including synthetic authenticated
bridge/editor and PF regressions; JS syntax and unique HTML IDs checked.
