# Development Handoff

## Current checkpoint — Battleboard 2.0 (December 14, 2026)

The technical audit has been completed against main `e5e547e` plus pinned
current Codex, Combat Lab and campaign snapshots. See
[MYSTARIA_INTEGRATION.md](MYSTARIA_INTEGRATION.md) for evidence, proposed interface,
architecture and risks; [ROADMAP.md](ROADMAP.md) for the active development
queue. Unmodified baseline: 86 Python and 31 Node JS tests passed on Linux.
No user data or live boards changed, and no Windows deployment verified.

**Stage 1 foundation — December 13:** The author deferred Stage 0a filtering
and directed development to proceed. PR #50 stays open/unmerged and current
export behavior is unchanged. Existing recovery PNG/recap metadata can contain
DM-only information.

Added tagged v2 encounter identity, backwards-compatible v1 PF1e adapter,
Mystaria manual-board adapter (C8 source revision), authenticated separate
encounter creation defaulting to Mystaria, CLI selection, and dedicated
offline Windows launcher. Legacy PF calculations are unchanged; they fail
closed in Mystaria rather than applying PF costs, AC, reach, attack or templates.
Manual positioning, Health, conditions, generic dice, notes, terrain, and
DM-entered initiative remain available. No automated Mystaria math implied.
Tested pure metadata-only PF1e conversion preparation, save/reload, undo/redo,
presets and recovery identity on synthetic files; no live migration or source
rewrites. 93 Python and 32 Node tests passed on Linux. Windows/browser visual
smoke and production bridge restart remain unverified. Stage 2a now adds explicit region terrain categories and nullable
DM-defined properties, surface/bed/depth, swimming/wading/submerged support,
physical extent and top-down/side representation. Geometry-only distance
reads return horizontal/3D base distance, signed elevation, footprint gap and
actual body gap/overlap when heights are known (otherwise unknown). No
automatic reach or movement cost. Legacy PF uses the same original metrics.
96 Python and 34 Node tests passed in Linux; Windows/browser smoke pending.
At Stage 2a terrain used editable regions only; Stage 5d below adds tile
brush and rectangular fill. No automatic terrain consequences, breath timer
or collision were introduced by Stage 2a.
**Stage 2b movement ledger implemented:** see [MOVEMENT_SYSTEM.md](MOVEMENT_SYSTEM.md).
Ordinary 30 ft foundation, approved effective-Movement ladder/cap and Dash x2/
Double Dash x4 with one/two committed actions. Ordinary action cost remains
unresolved by default; optional encounter ruling can specify 0/1, and DM
can select manual cost or explicitly configured Euclidean simple clear path.
No new game canon. Per round/token commitment persists with remaining movement
and manually recorded other actions. Plan paths by coordinates or selected
token drag capture, preview, confirm; normal drags are positional corrections.
Retreat first tile exemption flag (Double Dash only); terrain contacts
conservative and DM-adjudicated, no actual collision/ZOC check. Forced and
teleport displacement preserve ordinary allowance. Bridge edit operations
preview/digest and revision/idempotence tested; PNG recovery retains budget
not private path/ruling notes (same limited tactical backup scope).
102 Python and 36 Node tests pass, including PF regressions; Windows/real
browser smoke and deployed adapter remain unverified.
**Stage 3 combatant resources implemented:** see [COMBATANT_RESOURCES.md](COMBATANT_RESOURCES.md).
Native Combatant inspector, separate Health, Shimmer, personal Mana, named
independent reserves, visibility/bar flags, nullable supplied attributes and
combat stats. DM-confirmed single-pool adjustments and adjudicated ordinary-hit
emergency Shimmer Break (ceil 51% combined maximum, negate HP damage, preserve
Health/KO, forfeit reserve, 24h lockout). Resource event snapshots persist and
undo with encounter; remote native resource operations demand preview/digest.
No automatic ordinary damage routing, KO/recovery, calculations or sheet writes.
108 Python and 38 Node tests pass, no Windows/browser smoke or live deploy.
**Stage 4A action economy implemented:** see [ACTION_ECONOMY.md](ACTION_ECONOMY.md).
Movement and native action commitments share a two-action budget. Quick/Full
previews, single offensive commitment, prepared-defense declaration, turn holds,
explicit outcomes and initiative d20 + Agility/DM override. Advance respects
open actions, holds, exact initiative ties and player-decision boundaries. Adopts
in-progress legacy Mystaria turns with prior spending preserved. No attack,
channel expenditure, effects or reaction automation. PF unchanged.
117 Python and 40 Node tests pass; browser/Windows smoke and live MCP not performed.
**Stage 4B direct physical attack slice implemented:** see [DIRECT_ATTACKS.md](DIRECT_ATTACKS.md).
One committed Quick/Full attack with supplied effective values, natural die overrides,
critical confirmation, fixed AP, subtractive armor, and an exact revision preview.
Atomic Health/Shimmer adjustments for approved routes. Pause at unresolved overflow
and incapacitation, with manual adjustment available. Attack receipts are DM-only.
124 Python and 41 Node tests pass. Windows/browser and live deployment remain open.
**Stage 4B energy and hybrid attacks implemented:** one direct attack can carry
physical and energy HP damage. Apply AP and armor to the physical share, record
DM-adjudicated energy after defenses, combine and check critical/Shimmer once.
An unknown energy result holds a landed hit. Original receipts load unchanged.
131 Python and 42 Node tests pass. Windows/browser smoke and live deployment pending.
**Stage 4B Pressure and control checks implemented:** see [PRESSURE_AND_MANEUVERS.md](PRESSURE_AND_MANEUVERS.md).
DM-entered net Pressure adjusts Evasion and previewed Reflex, with Trapped at three.
One committed grapple, trip, shove, disarm or pin uses the higher of adjusted
Agility and Poise. A success waits for a DM effect and can add an explicit condition
label. A failure resolves the commitment without an effect.
137 Python and 43 Node tests pass. Windows visual smoke and live MCP deployment remain open.
**Stage 4B status buildup implemented:** see [STATUS_BUILDUP.md](STATUS_BUILDUP.md).
Default effective Health thresholds, delivered buildup, qualified reduction,
separate review clocks, and DM-managed exceptions. Health loss never promotes
severity independently. Active badges follow board visibility and full saves
retain the tracks. Status resolution remains DM-adjudicated for named effects.
145 Python and 45 Node tests pass. Windows visual smoke and live bridge deployment remain open.
**Named effect slice implemented:** see [NAMED_STATUS_EFFECTS.md](NAMED_STATUS_EFFECTS.md).
Burning ticks atomically on proper turn end with a reviewed cadence and
Health/Shimmer routing. Freeze and Binding profiles enforce their approved
movement and incapacitation limits; the DM supplies contextual counters and
actual limb, equipment and ability eligibility. 150 Python and 45 Node tests pass.
**Stage 5a target geometry implemented:** see [TACTICAL_TARGETING.md](TACTICAL_TARGETING.md).
Private revision-bound path and area candidates, geometry and configured terrain
contacts, DM-confirmed smoke tiles and Smoke Sense. No invented targeting or cover
rules. Browser overlay is preview-only. 155 Python and 45 Node tests pass. Live tunnel/Windows visuals still pending.
**Stage 5b prepared defense linkage implemented:** see [PREPARED_DEFENSES.md](PREPARED_DEFENSES.md).
Previously declared and spent preparation can hold the exact committed attack
before its result. Record actual trigger eligibility, explicit player reaction
decision and adjudicated outcome; no automatic shield, magic or costs.
158 Python and 46 JavaScript tests pass.
**Stage 6a deterministic NPC sequence implemented:** see [MYSTARIA_NPC_SEQUENCE.md](MYSTARIA_NPC_SEQUENCE.md).
One revisioned preview and approval for a bounded prefix of explicit NPC
operations, stopping before player decisions and unresolved reactions. One
atomic commit, deterministic supplied outcomes; no undisclosed rerolls,
fallbacks, automated PC choices or arbitrary map edits. 163 Python and 46 Node tests pass.
**Stage 7a reviewed character snapshot import implemented:** see [CHARACTER_IMPORT.md](CHARACTER_IMPORT.md).
Current-rule snapshots become distinct private tokens with immutable source
reference, optional effective statistics and independent resources. Older
SPD/injury sheets and Lab experimental inputs are not automatically converted.
No source records are written. 166 Python and 46 JavaScript tests pass.
**Stage 6b mechanical journal and local handoff implemented:** see
[MYSTARIA_EVENT_JOURNAL.md](MYSTARIA_EVENT_JOURNAL.md). Private committed-revision
records survive undo/redo/reload, with explicit recovery and retention gaps.
The reviewed local handoff chains the last confirmed cursor, persists an
idempotent verified private sidecar, and never writes a campaign repository.
173 Python and 46 Node tests pass.
**Stage 5c temporary battlefield zones implemented:** see [BATTLEFIELD_ZONES.md](BATTLEFIELD_ZONES.md).
Editable independent effects, volume contact, explicit DM-configured
obstruction/cover/hazard notes, player geometry, optional elapsed-round
deadline, and same-revision expiry/undo. Not ordinary supporting terrain.
176 Python and 47 JavaScript tests pass.
**Stage 5d terrain tile editing implemented:** see [TERRAIN_PAINT.md](TERRAIN_PAINT.md).
Named terrain layers support overhead brush, rectangular fill and erase
preview, stable cell identity and exact property inspection. Independent
regions and other layers survive editing; all changes are revisioned.
Combined synthetic loopback scenario exercises reviewed character import, manual
terrain/zone editing, smoke targeting, approved NPC sequences, PC preparation,
reaction hold, expiry, encounter termination, confirmed handoffs and save/reload.
180 Python and 49 JavaScript tests pass. No Windows or deployed-tunnel smoke is implied.
**Stage 5e falling damage and HP knockout implemented:** see
[FALL_AND_RECOVERY.md](FALL_AND_RECOVERY.md). Current Codex fall cap, qualified
water reduction, special dormant Guard rescue, confirmed surviving HP knockout,
first/repeat awakening and qualifying long-rest count reset. Actual rescue,
death, drowning and uncertain overflow remain adjudicated. The private
receipt and optional distinct HP-knockout marker persist; no automatic sleep
benefits or independent clock changes. Unconscious actors cannot spend actions,
paid movement or use prepared defense. 189 Python and 51 Node tests pass.
**Stage 5f environmental impacts and Buried implemented:** see
[ENVIRONMENTAL_IMPACTS.md](ENVIRONMENTAL_IMPACTS.md). Aimed velocity bands,
individual attack or one qualifying area Reflex per victim, DM natural
impact/DC, legal escape/cover outcomes, ordinary damage routing and separate
calculation of falling participant damage. Real Burial is a separate
DM-reviewed threshold/application, persistent with actual material, half
movement/Pressure or advanced incapacity. Dedicated tracked struggle/rescue
actions, actual clearance, and single still-dormant status Break. No inferred
geometry, material destruction, suffocation or simultaneous HP timing. 200 Python and 54 Node tests pass.
**Stage 5g layered traversal implemented:** see [LAYERED_TRAVERSAL.md](LAYERED_TRAVERSAL.md).
Private swept body/terrain contacts including circles, known water depth and
body immersion, distinct occupied elevations, teleport destination check,
configured obstacle/hazard review, fluid distance on attack path and explicit
layered Euclidean configured walking-cost policy. No universal aquatic mechanics,
ZOC, automatic cover/target legality or speculative terrain damage. Manual cost
and positional corrections remain available. 210 Python and 55 Node tests pass.
**Stage 5h fire and ash implemented:** see [FIRE_AND_ASH.md](FIRE_AND_ASH.md).
Managed material tiles, water/ice to Cold Ash, dry Hot Ash and one-minute
clock, reviewed round spread/smoke unit production, double ash movement,
eligible once-per-victim-turn Burning and separate actual dousing. Actual
action/resource, fuel, timing, medium/source legality and unfinished numerical
hazards remain DM-reviewed. New source Power excluded from legacy PNG recovery.
219 Python and 57 Node tests pass.
**Stage 5i advanced elemental statuses implemented:** see [ADVANCED_STATUS_EFFECTS.md](ADVANCED_STATUS_EFFECTS.md).
Erosion ER reference and full atomic transfer, Lightning reset/three affected
turns and reviewed actual lost action, Sonic sensors/Pressure/one-turn Stun and
persistent Deafened until actual magical healing. Explicit timing review blocks
unreviewed action/movement/turn transitions; known effect and unresolved
calculation/phase boundaries remain distinct. Manual reconciliation retains
actual pool and status tier. 231 Python and 59 Node tests pass.
**Stage 5j persistent and mental exceptions implemented:** see [STATUS_EXCEPTIONS.md](STATUS_EXCEPTIONS.md).
Dynamic Toxicity with active/residual/Afterglow, reviewed ordinary Health
bypass and tick; acute Hex stages, actual mana drain, single reviewed medical
crisis and separate chronic records; mental buildup/release at 1×/4× and
reviewed actual durations, Sleep/Coma incapacity and lawful counters. No
new poison specifications, automatic impossible/unknown routing, forced
player decisions or campaign changes. 241 Python and 62 Node tests pass.
**Stage 6c reviewed conditional/resumable NPC plans implemented:** see
[RESUMABLE_NPC_PLANS.md](RESUMABLE_NPC_PLANS.md). Exact explicit predicates,
first-match branches, isolated commit-semantics validation, a bounded approved
valid prefix and durable checkpoint in one encounter revision. Unknown
evidence, blocked actions and meaningful decisions pause, no PC choices or
implicit fallback. Reopen/resume uses the exact stored plan with a fresh
review after the pause. Consolidated receipts feed the existing verified local
handoff. 251 Python and 62 Node tests pass.
**Stage 6d-a campaign-bound archive and publication package implemented:** see
[CAMPAIGN_HANDOFF_PUBLICATION.md](CAMPAIGN_HANDOFF_PUBLICATION.md).
Preserve every subsequently confirmed local handoff; exact encounter-bound
create-only Markdown package and local connector-reported read-back,
offline large-file export, and disposable smoke fixture. Slate/Lillia
is distinct from Slate-DM/Rackette and Portia. GitHub metadata identified
both existing campaign repositories as public; raw logs require an explicitly
approved dedicated private `MyStalker/mystaria-slate-*` destination and live
visibility verification. No such repository is assumed or created, and
no real publication, portal deployment or live encounter mutation occurred.
259 Python and 62 Node tests pass.
**Stage 7b-a reviewed character field reconciliation implemented:** see
[CHARACTER_IMPORT.md](CHARACTER_IMPORT.md). A collapsible Tokens inspector
compares the exact same imported source's reviewed current-d20 snapshot,
lets the DM approve individual changed profile fields and selected existing
pool maxima/labels, and records a private partial source-review receipt.
Initial source identity/revision and actual current resources, statuses,
position, player control, action/movement budgets and initiative are
preserved. Reject omitted fields, stale approvals, legacy/PF, changed
reserve kinds and invalid live-capacity pairings. 265 Python and 65 Node
tests pass. The source investigation is unchanged; no direct conversion of
historical Lillia or experimental Lab sheets.
**Stage 7b-b map-first responsive workspace implemented:** see
[WORKSPACE_LAYOUT.md](WORKSPACE_LAYOUT.md). Independent inspector/initiative
docks, Focus map/Restore panels, same-column stacked dock on medium widths,
mobile vertical layout, global selected-combatant picker and native private
resource summary, grouped ruleset panels, compact secondary menus, actual
initiative/action ribbon and globally visible status. Existing control IDs,
canvas geometry, mechanical behavior and data/export schema are unchanged.
267 Python and 71 Node tests pass. Headless visual smoke was blocked by
missing Chromium executable; verify rendered Windows wide/medium/mobile,
focus restore and all forms before release.
**Stage 7c-a private mechanical history and local handoff UI implemented:**
see [MECHANICAL_HISTORY_EDITOR.md](MECHANICAL_HISTORY_EDITOR.md). Native
DM log opens revision-paged committed receipts, grouped compact mechanical
results and exact operation/receipt details, explicit gaps, verified
checkpoint and eligibility, reviewed initial baseline, exact digest
preview/confirm, archive lookup, compact DM report copy and full confirmed
private JSON download. New handoffs retain actual movement, exception
status and compact plan context; old confirmed records are immutable.
Confirm uses the existing atomic local handoff;
no initiative or revision advance, no external publication. Authenticated
local editor endpoints preserve encounter/ruleset scope including recovered
tabs; remote tools unchanged. 271 Python and 75 Node tests pass. Windows
rendered visual and deployed portal smoke still pending.
**Stage 7c-b source performance and release readiness implemented:**
[PERFORMANCE_READINESS.md](PERFORMANCE_READINESS.md) records a reproducible
64-token/128-cell benchmark (48 turns: primary 7.45 MB to 3.48 MB, median
commit 282 ms to 158 ms) and 96-turn deterministic attack/recovery workload
(72 attacks). Compact sorted JSON preserves all fields, schema and exact
prior backup bytes; metadata-only receipt lookup avoids copying whole
journals, including on retries beyond bounded history. No mechanical or
player export changes; full previous-save validation remains intact.
273 Python and 75 Node tests pass.
**December 16 — hosted transport restored (read-only verification):** After the
operator repaired the existing tunnel, both Portia and Slate board and DM-state
reads succeeded; the earlier hosted HTTP 429 failure was not reproduced.
The Slate route returned an empty revision-0 legacy v1 board with no tagged
Mystaria ruleset. The connected plugin catalog still did not advertise native
Mystaria targeting, NPC sequence/plan, event journal or handoff/publication
tools that are implemented in source. These observations verify transport,
not a deployed Mystaria release. No board writes, private publication, or
Windows smoke tests were performed.

**Next:** Update the local Battleboard checkout and the separate Mystaria
Local Test gateway/adapter to current source; preserve existing Portia binding,
launch a fresh disposable tagged v2 Mystaria fixture, restart the tunnel and
refresh plugin tool discovery. Verify the exact fixture identity and native
MCP tool registration before any approved synthetic writes. Execute the
[Windows release checks](docs/WINDOWS_RELEASE.md) and the
[hosted synthetic smoke](CAMPAIGN_HANDOFF_PUBLICATION.md#windows--hosted-synthetic-smoke).
Stage 6d-b remains pending that hosted verification and selection/verification
of an explicitly approved private publication destination. Real publication
requires separate DM authorization. Character integration follow-up requires
an approved current sheet format.
Contiguous flood-fill and full movement legality remain open; resolve source gaps first.
No changes to player-export filtering.
Current Mystaria Codex Dec 12 C8 is approved working canon, not all Lab policies.
No unapproved formulas or saved sheet migration. Resolve movement measurement,
resource routing edge cases and other source gaps as mapped in
[MYSTARIA_RULES_MAPPING.md](MYSTARIA_RULES_MAPPING.md).
Follow README PR review/backup/merge policy and keep this single checkpoint current.

## Historical implementation checkpoint (November 12, 2026)

**Checked:** November 12, 2026 (America/Chicago)  
**Repository:** https://github.com/MyStalker/fantasia-battleboard (private)  
**Foundation:** PRs [#1](https://github.com/MyStalker/fantasia-battleboard/pull/1) and [#2](https://github.com/MyStalker/fantasia-battleboard/pull/2) merged.  
**State engine:** PR [#3](https://github.com/MyStalker/fantasia-battleboard/pull/3) merged.  
**Manual editor:** PR [#4](https://github.com/MyStalker/fantasia-battleboard/pull/4) merged.  
**Manual editor follow-ups:** PRs [#5](https://github.com/MyStalker/fantasia-battleboard/pull/5) and [#6](https://github.com/MyStalker/fantasia-battleboard/pull/6) merged.  
**Player export:** PRs [#7](https://github.com/MyStalker/fantasia-battleboard/pull/7) and [#8](https://github.com/MyStalker/fantasia-battleboard/pull/8) merged.  
**Local move bridge:** PR [#9](https://github.com/MyStalker/fantasia-battleboard/pull/9) merged.
**Remote MCP adapter:** PR [#12](https://github.com/MyStalker/fantasia-battleboard/pull/12) merged.

## Current checkpoint

The offline editor runs on localhost and drives the revisioned Python encounter engine. The opt-in bridge applies ChatGPT Work token edits immediately, including moves, creation, renaming, deletion, HP, AC, altitude, footprint, portraits, and visibility. A batch is one saved change, and Undo history can restore multiple saved changes in one operation. The player preview and download use the same PNG from the allowlisted player snapshot.

Use the [manual editor guide](docs/MANUAL_EDITOR.md) for launch and file handling. The [state engine guide](docs/STATE_ENGINE.md) documents the engine commands and recovery.

Milestone 5 now includes the [PF1e movement ruler](docs/MOVEMENT_RULER.md). It measures horizontal routes between square centers and carries alternating diagonal costs across waypoints. The ruler lives in the editor view and clears on reload.

## Verified on Windows

- All 47 tests passed on Python 3.10.11 and 3.15.2. Chrome showed all six edit types and a staged, cropped JPEG portrait. Accept all proposals committed 13 proposals at one revision. Undo, redo, and reload preserved the expected token state.
- ChatGPT Work used `battleboard.bridge_client` to read a synthetic encounter at revision 0 and propose Scout's move from (5.5, 6.5) to (7.5, 6.5). Approval in the browser applied the move at revision 1. A repeated proposal returned the same receipt and the saved state and audit event matched the result.
- HTTP tests verified distinct listener routes and credentials, disabled-by-default startup, field rejection, expired and stale proposals, concurrent approval, undo, and applied receipt recovery.
- Browser checks verified the default empty map, anonymous tokens, individual stat reveals, hidden and visible artwork, terrain filtering, and a moved token. Reviewed labels at a 390px viewport. The preview and download linked to the same PNG. The downloaded sample was 1260 × 1047 with only IHDR, IDAT, and IEND chunks.
- HTTP tests verified independent field classification, missing and unknown classifications, private artwork, artwork replacement, and stale preview rejection.
- Follow-up browser checks verified independent snapping, free dragging, circular terrain bounds, custom color, undo/redo, and persistence of both terrain and snap preferences on reload.
- Browser checks verified token drag, exact coordinate display, HP and altitude changes, undo/redo, map replacement without coordinate changes, grid scale, terrain elevation edits, and portrait upload and cropping.
- After stopping and restarting the editor, the browser reopened the moved token at its exact saved X/Y coordinates and displayed the saved map, terrain, scale and portrait crop. Automated HTTP tests also cover asset replacement, resizing, origin checks, and invalid artwork.
- A Windows artwork upload into a deeply nested temporary path exposed a temporary filename length issue. The atomic writer now uses a short temporary filename. Browser artwork checks were repeated successfully using the local workspace save.

## Next milestone

The six-part demo walkthrough passed, and PR [#11](https://github.com/MyStalker/fantasia-battleboard/pull/11) added the local player PNG command. The [remote MCP adapter](docs/BRIDGE_PROTOCOL.md#connect-from-remote-chatgpt) passed its stdio and local approval tests.

The original [Milestone 4](docs/ACCEPTANCE_CRITERIA.md#m4-connected-bridge) hosted smoke test passed on Windows through Secure MCP Tunnel and the Fantasia Battleboard plugin in web ChatGPT Chat mode. It exercised a remote read, move proposal, local approval, and applied receipt. The approval queue was subsequently removed. The current adapter is scoped to the configured encounter and exposes board reads, immediate horizontal moves, and receipts. Restart the editor and tunnel client and refresh the plugin tools to load the direct-move version.

Continue [Milestone 5](docs/ACCEPTANCE_CRITERIA.md#m5-tactical-rules) with footprint-aware range and reach. Use Chat High for rules decisions and Work GPT-6.1 Sol High for implementation and verification. Follow the merge and backup policy in [README.md](README.md#development-policy).
